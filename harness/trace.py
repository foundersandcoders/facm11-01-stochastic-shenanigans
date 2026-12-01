"""Tracing: a JSON Lines record of what the harness did, for debugging crashes.

Each qa_harness session writes one file, <timestamp>-<pid>-<persona>.jsonl, with
one JSON object per line: "ts" (UTC), "event", then the event's fields:

    agent_start    persona, model, skills, tools (again after /use)
    turn_start     prompt
    model_response stop_reason, usage, content
    tool_call      name, arguments, result, is_error
    error          where, type, message, traceback

Files go in $QA_HARNESS_TRACE_DIR, else ~/.local/state/qa_harness/traces. Like
Claude Code's cleanupPeriodDays, traces older than $QA_HARNESS_TRACE_RETENTION_DAYS
(default 30) are deleted at startup.
"""

import json
import os
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path


def default_trace_dir():
    if os.environ.get("QA_HARNESS_TRACE_DIR"):
        return Path(os.environ["QA_HARNESS_TRACE_DIR"]).expanduser()
    state = os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state"
    return Path(state) / "qa_harness" / "traces"


def cleanup(directory, days):
    """Delete *.jsonl traces in `directory` not modified for more than `days` days."""
    cutoff = time.time() - days * 86400
    for path in Path(directory).glob("*.jsonl"):
        try:
            if path.stat().st_mtime < cutoff:
                path.unlink()
        except OSError:  # gone already, or not ours to delete
            continue


class Tracer:
    """Appends events to a JSONL file, flushing each one so a crash loses nothing."""

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._file = open(self.path, "a", encoding="utf-8")

    def event(self, kind, **fields):
        record = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "event": kind,
            **fields,
        }
        self._file.write(json.dumps(record, ensure_ascii=False, default=_jsonable) + "\n")
        self._file.flush()

    def error(self, where, exc):
        self.event(
            "error",
            where=where,
            type=type(exc).__name__,
            message=str(exc),
            traceback="".join(traceback.format_exception(exc)),
        )

    def close(self):
        self._file.close()


class NullTracer:
    """Tracing off: same interface, does nothing."""

    path = None

    def event(self, kind, **fields):
        pass

    def error(self, where, exc):
        pass

    def close(self):
        pass


def _jsonable(value):
    """Fallback for API objects (content blocks, usage...): pydantic models dump
    themselves, anything else becomes its attributes or its repr."""
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json", exclude_none=True)
    if hasattr(value, "__dict__"):
        return vars(value)
    return repr(value)
