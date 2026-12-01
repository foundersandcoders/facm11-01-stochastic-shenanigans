import json
from types import SimpleNamespace

from harness.trace import NullTracer, Tracer, default_trace_dir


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


def test_null_tracer_does_nothing():
    tracer = NullTracer()
    tracer.event("x", a=1)
    tracer.error("y", RuntimeError())
    tracer.close()
    assert tracer.path is None
