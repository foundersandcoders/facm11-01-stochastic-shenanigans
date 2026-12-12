import json
import os
import time
from types import SimpleNamespace

from harness.trace import Tracer, cleanup


def read(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_each_event_is_on_disk_before_close(tmp_path):
    """A crash may kill the process before close(); nothing should be lost."""
    tracer = Tracer(tmp_path / "t.jsonl")
    tracer.event("turn_start", prompt="héllo")

    [event] = read(tmp_path / "t.jsonl")
    assert event["event"] == "turn_start"
    assert event["prompt"] == "héllo"
    assert "ts" in event


def test_errors_carry_the_traceback(tmp_path):
    tracer = Tracer(tmp_path / "t.jsonl")
    try:
        raise KeyError("missing")
    except KeyError as exc:
        tracer.error("somewhere", exc)

    [event] = read(tmp_path / "t.jsonl")
    assert event["event"] == "error"
    assert event["where"] == "somewhere"
    assert event["type"] == "KeyError"
    assert "Traceback" in event["traceback"]
    assert "missing" in event["traceback"]


def test_api_objects_are_serialised(tmp_path):
    class Model:
        def model_dump(self, **kwargs):
            return {"type": "text", "text": "hi"}

    tracer = Tracer(tmp_path / "t.jsonl")
    tracer.event("x", content=[Model(), SimpleNamespace(a=1)], other=object())

    [event] = read(tmp_path / "t.jsonl")
    assert event["content"] == [{"type": "text", "text": "hi"}, {"a": 1}]
    assert event["other"].startswith("<object")


def test_cleanup_deletes_only_traces_older_than_the_retention(tmp_path):
    def make(name, age_days):
        path = tmp_path / name
        path.write_text("{}\n")
        then = time.time() - age_days * 86400
        os.utime(path, (then, then))
        return path

    old, recent, other = make("old.jsonl", 31), make("recent.jsonl", 29), make("notes.txt", 100)

    cleanup(tmp_path, 30)

    assert not old.exists()
    assert recent.exists()
    assert other.exists()
