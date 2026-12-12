"""evals/provider.py, the promptfoo provider (no harness run, no API calls)."""

import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).parent.parent
spec = importlib.util.spec_from_file_location("eval_provider", REPO / "evals" / "provider.py")
provider = importlib.util.module_from_spec(spec)
spec.loader.exec_module(provider)


def test_runs_the_harness_one_shot_with_json():
    assert provider.build_command("refine it", "qa") == [
        "uv", "run", "--project", str(REPO), "qa_harness", "qa", "-p", "refine it", "--json",
    ]


def test_reads_the_json_line_after_any_other_output():
    stdout = 'warning: something\n{"result": "draft", "stop_reason": "end_turn", "tool_calls": []}\n\n'
    assert provider.parse_output(stdout)["result"] == "draft"
    with pytest.raises(ValueError, match="no JSON"):
        provider.parse_output("nothing useful\n")


def test_call_api_runs_in_the_demo_folder_without_the_cache(monkeypatch):
    seen = {}

    def fake_run(args, **kwargs):
        seen.update(args=args, **kwargs)
        body = {"result": "draft", "stop_reason": "end_turn", "tool_calls": []}
        return subprocess.CompletedProcess(args, 0, stdout=json.dumps(body), stderr="")

    monkeypatch.setattr(provider.subprocess, "run", fake_run)
    response = provider.call_api("refine", {"config": {"persona": "qa"}}, {})
    assert response["output"]["result"] == "draft"
    assert seen["cwd"] == (REPO / "demo").resolve()
    assert seen["env"]["QA_HARNESS_CACHE"] == "off"


def test_failures_become_promptfoo_errors(monkeypatch):
    def timeout(args, **kwargs):
        raise subprocess.TimeoutExpired(args, 1)

    monkeypatch.setattr(provider.subprocess, "run", timeout)
    assert "did not finish" in provider.call_api("x", {}, {})["error"]
    monkeypatch.setattr(provider.subprocess, "run", lambda args, **kw: subprocess.CompletedProcess(args, 2, stdout="", stderr="boom"))
    assert "exit code 2" in provider.call_api("x", {}, {})["error"]
