"""Tracing: a JSON Lines record of what the harness did, for debugging crashes.

Each qa_harness session writes one file, <timestamp>-<persona>.jsonl, with one
JSON object per line. Every object has "ts" (UTC, ISO 8601), "elapsed_ms" since
the session started, and "event", which is one of:

    session_start  persona, model, argv
    turn_start     prompt
    model_response step, stop_reason, usage (tokens), duration_ms, content
    tool_call      step, name, arguments, result, is_error, duration_ms
    turn_end       stop_reason
    error          where, type, message, traceback
    session_end

The files go in $QA_HARNESS_TRACE_DIR, else the XDG state dir
(~/.local/state/qa_harness/traces). Tracing is on by default, so a trace already
exists when something crashes; `--no-trace` turns it off. Read one with e.g.
`jq . <file>`, or `tail -f` it while the agent runs.

Like Claude Code's cleanupPeriodDays, traces not modified for longer than
$QA_HARNESS_TRACE_RETENTION_DAYS (default 30, minimum 1) are deleted at startup.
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


DEFAULT_RETENTION_DAYS = 30


def retention_days():
    """$QA_HARNESS_TRACE_RETENTION_DAYS as a whole number of days >= 1.
    Raises ValueError if it is set to anything else."""
    raw = os.environ.get("QA_HARNESS_TRACE_RETENTION_DAYS", "").strip()
    if not raw:
        return DEFAULT_RETENTION_DAYS
    days = int(raw)  # ValueError if not a number
    if days < 1:
        raise ValueError(f"must be at least 1, got {days}")
    return days


def cleanup(directory=None, days=None, now=None):
    """Delete *.jsonl traces in `directory` not modified for more than `days`
    days. Returns how many were deleted. Files that vanish or can't be
    deleted (another session, permissions) are skipped."""
    directory = Path(directory) if directory else default_trace_dir()
    days = retention_days() if days is None else days
    cutoff = (time.time() if now is None else now) - days * 86400
    removed = 0
    for path in directory.glob("*.jsonl"):
        try:
            if path.stat().st_mtime < cutoff:
                path.unlink()
                removed += 1
        except OSError:
            continue
    return removed


class Tracer:
    """Appends events to a JSONL file, flushing each one so a crash loses nothing."""

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._file = open(self.path, "a", encoding="utf-8")
        self._start = time.monotonic()

    @classmethod
    def for_session(cls, persona, directory=None):
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        directory = Path(directory) if directory else default_trace_dir()
        return cls(directory / f"{stamp}-{os.getpid()}-{persona}.jsonl")

    def event(self, kind, **fields):
        record = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "elapsed_ms": round((time.monotonic() - self._start) * 1000),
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
        if not self._file.closed:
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
