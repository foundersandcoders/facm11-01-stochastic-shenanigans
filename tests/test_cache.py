"""The tool result cache, the adapter factory and harness/paths.py."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from harness import adapters, paths
from harness.adapters import AREAS, Area, CachedAdapter, Policy
from harness.adapters.references import LocalReferences
from harness.cache import (
    TOOLS_NAMESPACE,
    CachedText,
    CachedTools,
    DiskCache,
    cache_enabled,
    main,
    make_key,
    seed,
    tool_policy,
)
from harness.mcp.base import MCPServer, exposed_name

NOW = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)


@pytest.fixture
def cache(tmp_path):
    return DiskCache(tmp_path / "cache")


# --- keys and switches -----------------------------------------------------------

def test_keys_ignore_dict_order_and_change_with_any_input():
    assert make_key("t", {"a": 1, "b": 2}) == make_key("t", {"b": 2, "a": 1})
    assert make_key("t", {"a": 1}) != make_key("t", {"a": 2})
    assert make_key("t", {"a": 1}) != make_key("u", {"a": 1})


@pytest.mark.parametrize(("value", "on"), [(None, True), ("", True), ("on", True), ("off", False), ("OFF", False), ("0", False)])
def test_cache_can_be_switched_off(value, on):
    assert cache_enabled({} if value is None else {"QA_HARNESS_CACHE": value}) is on


# --- DiskCache --------------------------------------------------------------------

def test_put_then_get_and_the_file_says_what_produced_it(cache):
    cache.put("docs", "k1", {"text": "hi"}, 7, stored=NOW, tool="ctx__query", inputs={"q": "x"})
    assert cache.get("docs", "k1", now=NOW + timedelta(days=6)) == {"text": "hi"}
    entry = json.loads((cache.root / "docs" / "k1.json").read_text())
    assert entry["tool"] == "ctx__query"
    assert entry["inputs"] == {"q": "x"}
    assert entry["stored"] == "2026-12-12T12:00:00+00:00"
    assert entry["expires"] == "2026-12-19T12:00:00+00:00"


def test_expired_entries_are_misses_and_get_deleted(cache):
    cache.put("docs", "k1", {"text": "hi"}, 7, stored=NOW)
    assert cache.get("docs", "k1", now=NOW + timedelta(days=7)) is None
    assert not (cache.root / "docs" / "k1.json").exists()


def test_no_ttl_means_kept_until_the_inputs_change(cache):
    cache.put("pairwise", "k1", {"rows": []}, None, stored=NOW)
    assert cache.get("pairwise", "k1", now=NOW + timedelta(days=3650)) == {"rows": []}


def test_missing_or_broken_entries_are_misses(cache):
    assert cache.get("docs", "nope") is None
    (cache.root / "docs").mkdir(parents=True)
    (cache.root / "docs" / "bad.json").write_text("{not json")
    assert cache.get("docs", "bad") is None


def test_an_unwritable_cache_behaves_like_a_miss(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("not a folder")
    broken = DiskCache(blocker)
    broken.put("docs", "k", {"text": "x"}, 1)  # no exception
    assert broken.get("docs", "k") is None


def test_unserialisable_values_leave_no_temp_files(cache):
    cache.put("docs", "k", {"value": object()}, 1)  # default=str copes
    cache.put("docs", "bad", {"x": float("nan")}, 1)
    assert not list(cache.root.glob("*/*.tmp"))


def test_cleanup_deletes_expired_and_broken_entries_only(cache):
    cache.put("docs", "old", {"text": "a"}, 1, stored=NOW - timedelta(days=2))
    cache.put("docs", "new", {"text": "b"}, 30, stored=NOW)
    cache.put("pairwise", "forever", {"rows": []}, None, stored=NOW)
    (cache.root / "docs" / "broken.json").write_text("{")
    assert cache.cleanup(now=NOW) == 2
    assert sorted(p.stem for p in cache.root.glob("*/*.json")) == ["forever", "new"]
    assert cache.clear() == 2


# --- CachedTools ---------------------------------------------------------------------

class FakeTools:
    def __init__(self, results=None):
        self.calls = []
        self.results = results or {}

    def definitions(self):
        return [{"name": "docs__query"}, {"name": "jira__get"}]

    def call(self, name, arguments):
        self.calls.append((name, arguments))
        return self.results.get(name, (f"{name} result", False))

    def is_read_only(self, name):
        return True


def test_policy_tools_are_served_from_the_cache_after_the_first_call(cache):
    inner = FakeTools()
    tools = CachedTools(inner, cache, {"docs__query": 7})
    first = tools.call("docs__query", {"q": "useState", "version": "19"})
    second = tools.call("docs__query", {"version": "19", "q": "useState"})
    assert first == ("docs__query result", False)
    assert not getattr(first[0], "cached", False)
    assert second == ("docs__query result", False)
    assert isinstance(second[0], CachedText)
    assert inner.calls == [("docs__query", {"q": "useState", "version": "19"})]
    tools.call("docs__query", {"q": "useState", "version": "20"})  # a new version is a new entry
    assert len(inner.calls) == 2


def test_tools_outside_the_policy_always_run(cache):
    inner = FakeTools()
    tools = CachedTools(inner, cache, {"docs__query": 7})
    tools.call("jira__get", {"key": "STOS-1"})
    tools.call("jira__get", {"key": "STOS-1"})
    assert len(inner.calls) == 2
    assert tools.is_read_only("jira__get")
    assert tools.definitions() == inner.definitions()


def test_errors_are_never_cached(cache):
    inner = FakeTools({"docs__query": ("rate limited", True)})
    tools = CachedTools(inner, cache, {"docs__query": 7})
    assert tools.call("docs__query", {"q": "x"}) == ("rate limited", True)
    tools.call("docs__query", {"q": "x"})
    assert len(inner.calls) == 2
    assert not list(cache.root.glob("*/*.json"))


def test_the_policy_comes_from_the_servers_cache_fields():
    servers = [
        MCPServer("context7", "npx", cache={"resolve-library-id": 30, "query-docs": 7}),
        MCPServer("jira", "uvx"),
    ]
    assert tool_policy(servers) == {"context7__resolve-library-id": 30, "context7__query-docs": 7}
    assert exposed_name("my server", "a.b") == "my_server__a_b"


# --- seeding from traces ----------------------------------------------------------------

def _trace(tmp_path, events):
    path = tmp_path / "t.jsonl"
    path.write_text("\n".join(json.dumps(e) for e in events) + "\n{broken\n")
    return path


def test_seed_stores_successful_policy_calls_with_their_original_time(tmp_path, cache):
    recent = (NOW - timedelta(days=2)).isoformat()
    old = (NOW - timedelta(days=10)).isoformat()
    path = _trace(tmp_path, [
        {"ts": recent, "event": "tool_call", "name": "docs__query", "arguments": {"q": "a"}, "result": "A", "is_error": False},
        {"ts": recent, "event": "tool_call", "name": "docs__query", "arguments": {"q": "b"}, "result": "B", "is_error": True},
        {"ts": old, "event": "tool_call", "name": "docs__query", "arguments": {"q": "c"}, "result": "C", "is_error": False},
        {"ts": recent, "event": "tool_call", "name": "jira__get", "arguments": {}, "result": "J", "is_error": False},
        {"ts": recent, "event": "turn_start", "prompt": "hi"},
    ])
    assert seed([path], cache, {"docs__query": 7}, now=NOW) == 1
    tools = CachedTools(FakeTools(), cache, {"docs__query": 7})
    text, _ = tools.call("docs__query", {"q": "a"})
    assert text == "A"
    assert isinstance(text, CachedText)


def test_the_cli_needs_seed_or_clear(capsys):
    assert main([]) == 2
    assert "usage" in capsys.readouterr().err


# --- the adapter factory --------------------------------------------------------------

class Doubler:
    name, version = "doubler", "1"

    def __init__(self):
        self.calls = 0

    def double(self, x):
        self.calls += 1
        if x < 0:
            raise ValueError("negative")
        return {"value": x * 2}

    def other(self):
        return "not cached"


class Tripler(Doubler):
    name = "tripler"

    def double(self, x):
        return {"value": x * 3}


@pytest.fixture
def area(monkeypatch):
    spec = Area("QA_TEST_ADAPTER", "doubler", {"doubler": Doubler, "tripler": Tripler}, Policy({"double": None}))
    monkeypatch.setitem(AREAS, "test", spec)
    return "test"


def test_get_returns_the_default_implementation_wrapped_in_the_cache(area, cache):
    adapter = adapters.get(area, cache=cache, env={})
    assert isinstance(adapter, CachedAdapter)
    assert adapter.double(2) == {"value": 4}
    assert adapter.double(2) == {"value": 4}
    assert adapter._impl.calls == 1
    assert adapter.last_call_cached
    assert adapter.other() == "not cached"


def test_switching_implementation_never_returns_the_old_ones_results(area, cache):
    adapters.get(area, cache=cache, env={}).double(2)
    assert adapters.get(area, cache=cache, env={"QA_TEST_ADAPTER": "tripler"}).double(2) == {"value": 6}


def test_errors_propagate_and_are_not_cached(area, cache):
    adapter = adapters.get(area, cache=cache, env={})
    for _ in range(2):
        with pytest.raises(ValueError, match="negative"):
            adapter.double(-1)
    assert adapter._impl.calls == 2


def test_cache_off_returns_the_bare_implementation(area, cache):
    assert isinstance(adapters.get(area, cache=cache, env={"QA_HARNESS_CACHE": "off"}), Doubler)


def test_unknown_area_or_implementation_is_a_clear_error(area):
    with pytest.raises(ValueError, match="unknown adapter area"):
        adapters.get("nope")
    with pytest.raises(ValueError, match="choose one of: doubler, tripler"):
        adapters.get(area, env={"QA_TEST_ADAPTER": "quadrupler"})


def test_key_inputs_and_encoding_come_from_the_policy(monkeypatch, cache):
    policy = Policy({"double": 1}, key_inputs=lambda method, args, kwargs: {"x": args[0] % 10},
                    encode=lambda r: r["value"], decode=lambda v: {"value": v, "decoded": True})
    monkeypatch.setitem(AREAS, "mod", Area("QA_TEST_MOD", "doubler", {"doubler": Doubler}, policy))
    adapter = adapters.get("mod", cache=cache, env={})
    adapter.double(3)
    assert adapter.double(13) == {"value": 6, "decoded": True}  # same key: 13 % 10 == 3


def test_references_are_not_cached_by_default():
    assert isinstance(adapters.get("references", env={}), LocalReferences)


# --- paths --------------------------------------------------------------------------------

def test_paths_follow_xdg_and_overrides(monkeypatch, tmp_path):
    for name in ("XDG_STATE_HOME", "XDG_CACHE_HOME", "QA_HARNESS_LOG_DIR", "QA_HARNESS_TRACE_DIR", "QA_HARNESS_CACHE_DIR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    assert paths.state_dir() == tmp_path / ".local/state/qa_harness"
    assert paths.trace_dir() == tmp_path / ".local/state/qa_harness/traces"
    assert paths.cache_dir() == tmp_path / ".cache/qa_harness/cache"
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "xc"))
    monkeypatch.setenv("QA_HARNESS_LOG_DIR", "~/logs")
    assert paths.cache_dir() == tmp_path / "xc/qa_harness/cache"
    assert paths.log_dir() == Path(tmp_path / "logs")
    monkeypatch.setenv("QA_HARNESS_CACHE_DIR", str(tmp_path / "c"))
    assert paths.cache_dir() == tmp_path / "c"
