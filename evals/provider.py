"""promptfoo provider (EvalTarget, the default): runs the harness once per test.

    providers:
      - id: file://provider.py
        config: { persona: qa, cwd: ../demo, timeout: 900 }

Each call runs `uv run qa_harness <persona> -p <prompt> --json` in `cwd` and returns
an object with the reply text, the stop reason and every tool call the model asked
for ({name, arguments, ran, is_error}), so assertions can check the sections, the
AC-to-test mapping and that no tracker write ran without approval.

`cwd` defaults to ../demo: the agent sees the store and the tickets, but not evals/,
which holds the expected answers. Never cached: an eval must run the harness fresh.
"""

import json
import os
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
DEFAULTS = {"persona": "qa", "cwd": "../demo", "timeout": 900}


def build_command(prompt, persona):
    return ["uv", "run", "--project", str(REPO), "qa_harness", persona, "-p", prompt, "--json"]


def parse_output(stdout):
    """The harness prints one JSON object on the last non-empty line of stdout."""
    for line in reversed(stdout.strip().splitlines()):
        line = line.strip()
        if line.startswith("{"):
            return json.loads(line)
    raise ValueError("the harness printed no JSON result")


def call_api(prompt, options, context):
    config = {**DEFAULTS, **(options or {}).get("config", {})}
    cwd = (HERE / config["cwd"]).resolve()
    try:
        done = subprocess.run(
            build_command(prompt, config["persona"]),
            cwd=cwd,
            env={**os.environ, "QA_HARNESS_CACHE": "off"},  # docs lookups must be fresh too
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=int(config["timeout"]),
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {"error": f"qa_harness did not finish within {config['timeout']}s"}
    try:
        result = parse_output(done.stdout)
    except ValueError as exc:
        return {"error": f"{exc} (exit code {done.returncode}): {done.stderr.strip()[-2000:]}"}
    return {"output": result, "metadata": {"exitCode": done.returncode}}
