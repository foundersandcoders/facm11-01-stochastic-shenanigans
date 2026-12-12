"""The tool result cache: one store for adapters and for MCP tools the model calls.

    cache = DiskCache()                         # $QA_HARNESS_CACHE_DIR, else XDG cache
    cache.put("pairwise", key, {"rows": [...]}, ttl_days=None)   # None = keep
    cache.get("pairwise", key)                  # the value, or None (missing/expired)

Two entry points share the store (docs/specs/qa-frameworks-plan.md, "Caching"):

- CachedAdapter (harness/adapters): wraps whichever adapter implementation is
  selected, by the area's policy.
- CachedTools (here): wraps the agent's tool provider; only tools in the policy
  (read-only lookups such as Context7's) are cached, keyed by name + arguments.

Each entry is one JSON file, <cache_dir>/<namespace>/<key>.json, holding the value
and what produced it (implementation, version, inputs, stored, expires), so it is
readable and safe to delete by hand. Errors are never stored. QA_HARNESS_CACHE=off
turns caching off.

    python -m harness.cache seed     # store earlier successful calls from the traces
    python -m harness.cache clear    # delete every entry
"""

import hashlib
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Protocol

from harness import paths

TOOLS_NAMESPACE = "tools"


def cache_enabled(env=None):
    env = os.environ if env is None else env
    return env.get("QA_HARNESS_CACHE", "").strip().lower() not in ("off", "0", "false", "no")


def make_key(*parts):
    """SHA-256 of the parts as canonical JSON (sorted keys), so equal inputs give
    equal keys whatever their dict order."""
    blob = json.dumps(parts, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _now():
    return datetime.now(timezone.utc)


class Cache(Protocol):
    def get(self, namespace: str, key: str) -> dict | None: ...

    def put(self, namespace: str, key: str, value: dict, ttl_days: int | None, **about) -> None: ...


class DiskCache:
    """JSON files under one directory. Never raises for a broken or unwritable entry:
    a cache that fails behaves like a cache that missed."""

    def __init__(self, root=None):
        self.root = Path(root) if root else paths.cache_dir()

    def _path(self, namespace, key):
        return self.root / namespace / f"{key}.json"

    def get(self, namespace, key, now=None):
        path = self._path(namespace, key)
        try:
            entry = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if _expired(entry, now or _now()):
            path.unlink(missing_ok=True)
            return None
        return entry.get("value")

    def put(self, namespace, key, value, ttl_days=None, stored=None, **about):
        """`about` (implementation, version, inputs...) is kept for people reading the file."""
        stored = stored or _now()
        entry = {
            **about,
            "stored": stored.isoformat(timespec="seconds"),
            "expires": (stored + timedelta(days=ttl_days)).isoformat(timespec="seconds")
            if ttl_days is not None
            else None,
            "value": value,
        }
        path = self._path(namespace, key)
        tmp_name = None
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                "w", dir=path.parent, delete=False, suffix=".tmp", encoding="utf-8"
            ) as tmp:
                tmp_name = tmp.name
                json.dump(entry, tmp, ensure_ascii=False, indent=1, default=str)
            os.replace(tmp_name, path)  # readers never see a half-written entry
        except (OSError, TypeError, ValueError):
            if tmp_name:
                Path(tmp_name).unlink(missing_ok=True)

    def cleanup(self, now=None):
        """Delete expired and unreadable entries. Returns how many were deleted."""
        now = now or _now()
        deleted = 0
        for path in self.root.glob("*/*.json"):
            try:
                entry = json.loads(path.read_text(encoding="utf-8"))
                stale = _expired(entry, now)
            except (OSError, ValueError):
                stale = True
            if stale:
                path.unlink(missing_ok=True)
                deleted += 1
        return deleted

    def clear(self):
        deleted = 0
        for path in self.root.glob("*/*.json"):
            path.unlink(missing_ok=True)
            deleted += 1
        return deleted


def _expired(entry, now):
    expires = entry.get("expires") if isinstance(entry, dict) else "broken"
    if expires is None:
        return False
    try:
        return datetime.fromisoformat(expires) <= now
    except (TypeError, ValueError):
        return True


class CachedText(str):
    """A tool result served from the cache; the agent records `cached` in the trace."""

    cached = True


class CachedTools:
    """Wraps a tool provider; serves the tools named in `policy` from the cache.

    policy: {exposed tool name: days to keep}. Only read-only, pure lookups belong
    in it (Context7's resolve-library-id and query-docs). The key is the tool name
    plus the arguments, so a new query or library version is a new entry. Errors
    are passed through and never stored.
    """

    def __init__(self, tools, cache, policy):
        self._tools = tools
        self._cache = cache
        self._policy = dict(policy)

    def __getattr__(self, name):  # is_read_only, refusal, ... go to the wrapped provider
        return getattr(self._tools, name)

    def definitions(self):
        return self._tools.definitions()

    def call(self, name, arguments):
        if name not in self._policy:
            return self._tools.call(name, arguments)
        key = make_key(name, arguments)
        hit = self._cache.get(TOOLS_NAMESPACE, key)
        if hit is not None and isinstance(hit.get("text"), str):
            return CachedText(hit["text"]), False
        text, is_error = self._tools.call(name, arguments)
        if not is_error:
            self._cache.put(
                TOOLS_NAMESPACE, key, {"text": text}, self._policy[name], tool=name, inputs=arguments
            )
        return text, is_error


def tool_policy(servers):
    """{exposed tool name: days} from the MCP servers' `cache` fields."""
    from harness.mcp.base import exposed_name

    return {
        exposed_name(server.name, tool): days
        for server in servers
        for tool, days in (getattr(server, "cache", None) or {}).items()
    }


def seed(trace_files, cache, policy, now=None):
    """Store successful tool calls the policy allows from earlier traces, using each
    event's timestamp for expiry (an old lookup expires as if stored back then).
    Returns how many entries were stored."""
    now = now or _now()
    stored = 0
    for path in sorted(trace_files):
        try:
            lines = Path(path).read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for line in lines:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if event.get("event") != "tool_call" or event.get("is_error") or event.get("name") not in policy:
                continue
            if not isinstance(event.get("result"), str):
                continue
            try:
                when = datetime.fromisoformat(event["ts"])
            except (KeyError, TypeError, ValueError):
                continue
            days = policy[event["name"]]
            if days is not None and when + timedelta(days=days) <= now:
                continue  # would be expired already
            cache.put(
                TOOLS_NAMESPACE,
                make_key(event["name"], event.get("arguments")),
                {"text": event["result"]},
                days,
                stored=when,
                tool=event["name"],
                inputs=event.get("arguments"),
                seeded_from=Path(path).name,
            )
            stored += 1
    return stored


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args not in (["seed"], ["clear"]):
        print("usage: python -m harness.cache seed|clear", file=sys.stderr)
        return 2
    cache = DiskCache()
    if args == ["clear"]:
        print(f"deleted {cache.clear()} cache entries from {cache.root}")
        return 0
    from dotenv import load_dotenv

    from harness.mcp import discover

    load_dotenv()
    policy = tool_policy(discover())
    count = seed(paths.trace_dir().glob("*.jsonl"), cache, policy)
    print(f"stored {count} cache entries from traces in {paths.trace_dir()} (tools: {', '.join(sorted(policy)) or 'none'})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
