"""Where the harness keeps its files, in one place (XDG base directories).

    state_dir()  $XDG_STATE_HOME/qa_harness   (default ~/.local/state/qa_harness)
    log_dir()    $QA_HARNESS_LOG_DIR,   else state_dir()/logs     MCP server stderr
    trace_dir()  $QA_HARNESS_TRACE_DIR, else state_dir()/traces   session traces
    cache_dir()  $QA_HARNESS_CACHE_DIR, else $XDG_CACHE_HOME/qa_harness/cache
                                         (default ~/.cache/qa_harness/cache)

State is kept (it matters if lost, e.g. the dependency watcher's "already seen"
list); cache can be deleted at any time and is rebuilt as needed.
"""

import os
from pathlib import Path

APP = "qa_harness"


def _xdg(variable, default):
    return Path(os.environ.get(variable) or Path.home() / default)


def _override(variable):
    value = os.environ.get(variable)
    return Path(value).expanduser() if value else None


def state_dir():
    return _xdg("XDG_STATE_HOME", ".local/state") / APP


def log_dir():
    return _override("QA_HARNESS_LOG_DIR") or state_dir() / "logs"


def trace_dir():
    return _override("QA_HARNESS_TRACE_DIR") or state_dir() / "traces"


def cache_dir():
    return _override("QA_HARNESS_CACHE_DIR") or _xdg("XDG_CACHE_HOME", ".cache") / APP / "cache"
