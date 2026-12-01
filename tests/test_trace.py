import json
import os
from types import SimpleNamespace

import pytest

from harness.trace import (
    DEFAULT_RETENTION_DAYS,
    NullTracer,
    Tracer,
    cleanup,
    default_trace_dir,
    retention_days,
)


def read(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_writes_one_json_object_per_event(tmp_path):
    tracer = Tracer(tmp_path / "t.jsonl")
    tracer.event("turn_start", prompt="héllo")
    tracer.event("turn_end", stop_reason="end_turn")
    tracer.close()

    events = read(tmp_path / "t.jsonl")
    assert [e["event"] for e in events] == ["turn_start", "turn_end"]
    assert events[0]["prompt"] == "héllo"
    assert {"ts", "elapsed_ms"} <= events[0].keys()


def test_each_event_is_on_disk_before_close(tmp_path):
    """A crash may kill the process before close(); nothing should be lost."""
    tracer = Tracer(tmp_path / "t.jsonl")
    tracer.event("turn_start", prompt="x")

    assert read(tmp_path / "t.jsonl")[0]["event"] == "turn_start"


def test_errors_carry_the_traceback(tmp_path):
    tracer = Tracer(tmp_path / "t.jsonl")
    try:
        raise KeyError("missing")
    except KeyError as exc:
        tracer.error("somewhere", exc)

    [event] = read(tmp_path / "t.jsonl")
    assert event["event"] == "error" and event["where"] == "somewhere"
    assert event["type"] == "KeyError"
    assert "Traceback" in event["traceback"] and "missing" in event["traceback"]


def test_api_objects_are_serialised(tmp_path):
    class Model:
        def model_dump(self, **kwargs):
            return {"type": "text", "text": "hi"}

    tracer = Tracer(tmp_path / "t.jsonl")
    tracer.event("x", content=[Model(), SimpleNamespace(a=1)], other=object())

    [event] = read(tmp_path / "t.jsonl")
    assert event["content"] == [{"type": "text", "text": "hi"}, {"a": 1}]
    assert event["other"].startswith("<object")


def test_session_files_land_in_the_trace_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("QA_HARNESS_TRACE_DIR", str(tmp_path / "traces"))

    tracer = Tracer.for_session("dev")

    assert default_trace_dir() == tmp_path / "traces"
    assert tracer.path.parent == tmp_path / "traces"
    assert tracer.path.name.endswith("-dev.jsonl")


def test_default_dir_is_under_xdg_state(tmp_path, monkeypatch):
    monkeypatch.delenv("QA_HARNESS_TRACE_DIR", raising=False)
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))

    assert default_trace_dir() == tmp_path / "qa_harness" / "traces"


DAY = 86400


def make_trace(directory, name, age_days, now):
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_text("{}\n")
    os.utime(path, (now - age_days * DAY, now - age_days * DAY))
    return path


def test_cleanup_deletes_only_traces_older_than_the_retention(tmp_path):
    now = 1_800_000_000
    old = make_trace(tmp_path, "old.jsonl", 31, now)
    recent = make_trace(tmp_path, "recent.jsonl", 29, now)
    other = make_trace(tmp_path, "notes.txt", 100, now)

    assert cleanup(tmp_path, days=30, now=now) == 1

    assert not old.exists()
    assert recent.exists() and other.exists()


def test_cleanup_uses_the_env_retention(tmp_path, monkeypatch):
    now = 1_800_000_000
    make_trace(tmp_path, "a.jsonl", 8, now)
    make_trace(tmp_path, "b.jsonl", 6, now)
    monkeypatch.setenv("QA_HARNESS_TRACE_RETENTION_DAYS", "7")

    assert cleanup(tmp_path, now=now) == 1
    assert [p.name for p in tmp_path.iterdir()] == ["b.jsonl"]


def test_cleanup_of_a_missing_dir_is_a_no_op(tmp_path):
    assert cleanup(tmp_path / "nope", days=30) == 0


def test_retention_defaults_to_thirty_days(monkeypatch):
    monkeypatch.delenv("QA_HARNESS_TRACE_RETENTION_DAYS", raising=False)
    assert retention_days() == DEFAULT_RETENTION_DAYS == 30


@pytest.mark.parametrize("value", ["0", "-3", "soon"])
def test_retention_must_be_a_whole_number_of_days(monkeypatch, value):
    monkeypatch.setenv("QA_HARNESS_TRACE_RETENTION_DAYS", value)
    with pytest.raises(ValueError):
        retention_days()


def test_null_tracer_does_nothing():
    tracer = NullTracer()
    tracer.event("x", a=1)
    tracer.error("y", RuntimeError())
    tracer.close()
    assert tracer.path is None
