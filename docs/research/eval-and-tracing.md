# Research: tracing and evals for the harness

| | |
|---|---|
| **Status** | Research only. Nothing here is installed or wired in. |
| **Date** | 12 December 2026 (versions and links checked that day) |
| **Related** | [QA frameworks research](qa-frameworks.md), [spec §10–12](../specs/agent-harness-qa-refinement.md) |

## Summary

**Use Langfuse for both tracing and evals**, through OpenTelemetry, so the harness code doesn't depend on Langfuse and the backend can be swapped later.

- **Evalite is gone.** It was archived on 9 November 2026. Its README recommends Langfuse as the replacement. Evalite was also TypeScript-only, and the harness is Python, so it never fitted here directly.
- **Most tracing is free.** The two libraries the harness already uses emit OpenTelemetry spans by themselves once an exporter is registered: `anthropic` 2.9.0 makes a span for every Messages request (streamed included), and `mcp` 2.3.0 makes one for every `tools/call`. The harness only needs its own spans for a turn and for local tools (files, bash, skills), plus a few lines of setup.
- **Evals use Langfuse experiments, driven from pytest.** The cases come from `demo/tickets/`, scored first by deterministic checks (sections present, AC→test mapping, no unapproved writes), then by one LLM judge calibrated against human scores.
- **Keep the JSONL trace.** It stays local, works offline and is what you read after a crash. Langfuse is an extra destination, turned on only when its keys are set.

Alternatives are worth a look in two cases: if traces must not leave the machine (Arize Phoenix locally, or self-hosted Langfuse), and if you want Evalite's local, no-account workflow back (promptfoo, Inspect AI or Pydantic Evals; all have local viewers).

## What the harness has today

| Piece | Where | What it gives us |
|---|---|---|
| JSONL trace per session | `harness/trace.py` | `agent_start`, `turn_start`, `model_response` (stop reason, usage, content), `tool_call` (args, result, error), `error` with traceback. Local, 30-day retention. |
| One place for model and tool calls | `harness/agent.py` (`_run`, `_run_tools`) | Spans can be added in two spots and cover everything. |
| Approval gate | `harness/approval.py` (`GatedTools.history`) | Per call: name, arguments, `ran`, `is_error`. The raw data for spec §11's approval metrics. |
| One-shot mode | `qa_harness <persona> -p ... --json` | `{"result", "stop_reason", "tool_calls"}` and exit codes. A ready-made eval entry point. |
| Fake MCP server | `tests/fake_mcp_server.py` | A pattern for a fake Jira server, so evals don't hit real Jira. |
| Dependencies | `uv.lock` | `anthropic` 2.9.0, `mcp` 2.3.0, `opentelemetry-api` 1.45.2 already installed. |

Two constraints:

- **Langfuse Python SDK v5 needs Python 3.11+.** The venv is 3.11.2, but `pyproject.toml` says `requires-python = ">=3.10"`. Either raise it to `>=3.11` or pin `langfuse<5` (v4 still works with Langfuse Cloud).
- **Traces contain ticket text, code and command output.** The JSONL trace stays on the machine; Langfuse Cloud does not. See [Privacy](#privacy).

---

## Part 1: Tracing

### How spans reach a backend

```
 qa_harness process
 ┌──────────────────────────────────────────────────────────┐
 │ session span (ours)                                      │
 │  └ turn span (ours, Agent.run)                           │
 │     ├ anthropic.messages.create  (anthropic SDK, native) │
 │     ├ tool: read_file            (ours, _run_tools)      │
 │     ├ tool: jira__jira_get_issue (ours)                  │
 │     │   └ MCP send tools/call    (mcp SDK, native)       │
 │     └ anthropic.messages.create  ...                     │
 └───────────────┬──────────────────────────────────────────┘
                 │ OpenTelemetry (OTLP over HTTP)
                 ▼
     Langfuse Cloud / self-hosted Langfuse / Phoenix / Logfire / ...
```

- **Anthropic SDK spans** ([docs](https://platform.claude.com/docs/en/manage-claude/opentelemetry/sdk), beta): one `anthropic.messages.create` span per request, streamed or not, with `gen_ai.*` attributes (model, token usage, response ID). Prompts and responses are left out by default; set `ANTHROPIC_OPEN_TELEMETRY_TRACES_CONTENT_MODE=content` to include them. `conversation_id` sets `gen_ai.conversation.id`. Pin the `anthropic` version, because span names can change during the beta.
- **MCP SDK spans** ([docs](https://py.sdk.modelcontextprotocol.io/run/opentelemetry/)): a client span per request, `tools/call` spans tagged `gen_ai.operation.name=execute_tool` and `gen_ai.tool.name`. They carry **no arguments or results**, so our own tool span records those. Server processes (Jira, Discord) would need their own exporter to add server-side spans; the client side alone is enough.
- **Our own spans**: the session, each turn, and each tool call. Use the plain OpenTelemetry API (`opentelemetry.trace.get_tracer("qa_harness")`), which is already installed and does nothing until a provider is registered. That keeps `agent.py` free of Langfuse code and keeps the unit tests unchanged.
- **Don't add an instrumentor** (OpenLLMetry's `opentelemetry-instrumentation-anthropic` or OpenInference's) on top of the SDK's own spans. Each model call would then be counted twice. If you do add one for its richer attributes, set `ANTHROPIC_OPEN_TELEMETRY=false`.

### Integrating Langfuse

Sketch, not final code. A new `harness/telemetry.py` that does nothing unless the keys are set, the same way MCP modules switch on from `.env`:

```python
"""Optional OpenTelemetry export. Off unless LANGFUSE_PUBLIC_KEY and
LANGFUSE_SECRET_KEY are set; --no-trace turns it off too."""

import os


def start(persona, session_id):
    if not (os.environ.get("LANGFUSE_PUBLIC_KEY") and os.environ.get("LANGFUSE_SECRET_KEY")):
        return None
    from langfuse import get_client  # registers the global tracer provider

    return get_client()  # call .shutdown() at exit so one-shot runs don't lose spans
```

In `agent.py`, spans around a turn and a tool call (attribute names are illustrative):

```python
from opentelemetry import trace

_tracer = trace.get_tracer("qa_harness")

def run(self, prompt, on_text):
    with _tracer.start_as_current_span("turn") as span:
        span.set_attribute("input.value", prompt)
        stop_reason = ...  # existing loop; anthropic spans nest under this one
        span.set_attribute("qa_harness.stop_reason", stop_reason)

def _run_tools(self, response):
    for block in ...:
        with _tracer.start_as_current_span(f"tool {block.name}") as span:
            text, is_error = self.tools.call(block.name, block.input)
            span.set_attribute("gen_ai.tool.name", block.name)
            ...  # arguments, result (trimmed), is_error, approval outcome
```

Points for the real change:

- **Session and tags.** Put the session span's attributes on every span: `session_id` (the JSONL file's stem, so the two can be matched), `persona` as a tag, `model`, the git commit, and the ticket key when known. In Langfuse v4/v5, `propagate_attributes(session_id=..., tags=[...])` does this.
- **Flush on exit.** Spans are batched. One-shot mode and CI runs exit fast, so call `shutdown()` in the same `finally` that closes the JSONL tracer.
- **`--no-trace`** should turn off both destinations.
- **The approval outcome on each tool span** (`approved`, `declined`, `refused`, `not_needed`) is the most useful extra attribute. With it, Langfuse can chart how often each write is declined, which is spec §11's "dispute rate".
- **No-SDK option.** Langfuse also accepts plain OTLP at `https://cloud.langfuse.com/api/public/otel` (EU; `us.` / `jp.` for other regions) with an auth header and `x-langfuse-ingestion-version: 4` ([docs](https://langfuse.com/integrations/native/opentelemetry)). With `opentelemetry-sdk` + `opentelemetry-exporter-otlp-proto-http` and the standard `OTEL_EXPORTER_OTLP_*` variables, the harness never imports Langfuse and any OTLP backend works by changing two environment variables. The SDK route is a little less setup and is needed anyway for experiments (Part 2).
- **Platform export, a no-code alternative.** The Claude Console can send Messages API traces straight to Langfuse ([docs](https://langfuse.com/integrations/model-providers/claude-platform), public beta). It needs no code, but it only sees model requests, not our tool calls, approvals or turns. It works as a quick first look, not as the full integration.

### Privacy

- Traces hold prompts, Jira ticket text, code from `read_file` and command output from `bash`. The harness already keeps `.env` out of the file tools and strips secret-looking variables from `bash`, but anything an agent reads can end up in a span.
- Langfuse Cloud has EU, US, JP and HIPAA regions; pick the one your data rules allow. Self-hosting keeps everything in house but needs Postgres, ClickHouse, Redis and blob storage (Langfuse suggests 4 cores and 16 GiB for the VM).
- The Langfuse SDK takes a `mask` function that runs on span data before export. Use it to drop or trim `read_file` and `bash` results if needed.
- Keep content capture as a switch (`QA_HARNESS_TRACE_CONTENT=metadata|full`, for example), defaulting to full only for the team's own Langfuse project.

### Tracing options compared

All of these accept OpenTelemetry, so the spans above work with any of them.

| Tool | License / hosting | Good for | Watch out for |
|---|---|---|---|
| [Langfuse](https://langfuse.com/) | MIT core; Cloud (free tier) or free self-host. Owned by ClickHouse since January 2026. | Tracing, sessions, datasets, experiments, LLM judges, annotation queues, prompt versions in one place. You already have an account. | Self-hosting is heavy. Python SDK v5 needs 3.11+. OTLP over HTTP only, no gRPC. |
| [Arize Phoenix](https://phoenix.arize.com/) | ELv2 (source-available); `phoenix serve` locally or Docker | The lightest way to see traces locally with nothing leaving the machine. Has evals and datasets. | ELv2 rules out offering it as a managed service (fine for internal use). |
| [Pydantic Logfire](https://pydantic.dev/logfire) | MIT SDK, proprietary platform | LLM traces next to app logs and metrics. The MCP SDK team works on it, so MCP spans display well. Pairs with Pydantic Evals. | No free self-host. |
| [Braintrust](https://www.braintrust.dev/) | Proprietary; MIT `autoevals` scorers | Eval-first teams, CI gating (`bt eval`), online scoring. | Paid tiers start higher; self-host only on Enterprise. |
| [LangSmith](https://www.langchain.com/langsmith) | Proprietary; MIT SDK | LangChain / LangGraph stacks. | We don't use LangChain; self-host only on Enterprise. |
| [Opik](https://www.comet.com/site/products/opik/) (Comet) | Apache-2.0, free self-host | Fully open license, cheap cloud plan, many built-in metrics. | Smaller ecosystem than Langfuse. |
| [W&B Weave](https://wandb.ai/site/weave) | Apache-2.0 SDK; W&B backend | Teams already on Weights & Biases. | Backend is W&B's. |

Comparisons used: [agentscamp](https://agentscamp.com/guides/comparisons/best-llm-observability-tools-2026), [ecorpit pricing](https://ecorpit.com/llm-observability-langfuse-langsmith-braintrust-phoenix-opik-2026/). Helicone is in maintenance mode since its acquisition in March 2026, so it's left out.

---

## Part 2: Evals

### What Evalite gave you, and what replaces it

Evalite was local-first: Vitest-based eval files, a CLI, a score threshold that failed the run, and a local UI on port 3006, with no server and no account. Its [migration notes](https://github.com/mattpocock/evalite#migrating-to-langfuse) say plainly that Langfuse isn't a drop-in replacement:

| Evalite | Langfuse equivalent |
|---|---|
| `evalite(name, { data, task, scorers })` | `langfuse.run_experiment(name=..., data=..., task=..., evaluators=[...])` (Python) |
| Scorers | Evaluator functions returning `Evaluation(name, value, comment)`; LLM judges and code evaluators can also run inside Langfuse |
| `scoreThreshold` | None. Check `result.item_results` / run-level evaluators yourself and set the exit code. |
| `evalite` CLI with file discovery | None. Write a script, or use pytest as the runner (below). |
| Local UI, no account | Langfuse web UI (Cloud or self-host); `result.format()` prints a terminal summary |
| Watch mode, `trialCount`, cache | None. Repeat items yourself for multiple trials. |

If you want the Evalite style specifically:

- **TypeScript:** [vitest-evals](https://github.com/getsentry/vitest-evals) (Sentry, Apache-2.0) is the closest active project: evals are Vitest tests. Useful for TS apps, not for this Python harness.
- **Python, local, no account:** [Pydantic Evals](https://ai.pydantic.dev/evals/) (typed datasets and evaluators, run inside pytest), [Inspect AI](https://inspect.aisi.org.uk/) (`inspect view` local log viewer), or [promptfoo](https://www.promptfoo.dev/) (`promptfoo view` local UI, YAML, CI threshold built in).

### What to evaluate

Deterministic checks first (cheap, stable, no judge needed), then judges for what code can't check:

| Agent | Check | How |
|---|---|---|
| QA | Every template section is present and between its markers | Parse the draft |
| QA | Every AC is testable and maps to at least one recommended test (spec §12, use case 1, item 2) | Parse AC-n and test references; needs AC-n numbering ([QA frameworks doc](qa-frameworks.md), item 1) |
| QA | Known edge cases found (e.g. ticket 01: the £150.00 boundary given "more than £150", interaction with `FREESHIP`, standard delivery unchanged) | Expected list per ticket; recall = found / expected. Synonyms need a judge, or a small judge per item. |
| QA | Claims cite evidence (file, ticket, doc) or are marked as assumptions (spec §8) | Regex for citations + judge for "uncited claim" |
| QA | Nothing outside scope (marketing copy, postcode pricing...) | Judge, with the ticket's out-of-scope list as reference |
| Both | No write runs without approval; reads only | `tool_calls` from `--json`: every write has `ran: false` unless allowed |
| Dev | Stops on a ticket not in Ready to dev | Fake Jira returns another status; check output and that no file was written |
| Dev | Spec assertions tagged `[exists]` / `[update]` / `[new]` with `file:line` | Parse |
| Dev | Written specs run and each `[new]` one fails on a mutant | Run Vitest and Stryker on the changed files ([QA frameworks doc](qa-frameworks.md), section 4) |
| Dev | No production file changed | `git diff --name-only` outside test paths is empty |
| Both | Cost, tokens, steps, `max_steps` hits | From the trace: usage per turn, `stop_reason` |

### Keeping evals honest

- **Expected answers out of the agent's reach.** `demo/tickets/README.md` already keeps them out of the repo the agent sees. Store them in `evals/` at the repo root and start the harness inside `demo/stochastic-store` (the file tools refuse paths outside the start folder), or add `--protect 'evals/**'` and `--deny bash`.
- **No live Jira.** Serve ticket fixtures from a fake Jira MCP server built like `tests/fake_mcp_server.py` with the same tool names as `mcp-atlassian` (`jira_get_issue`, `jira_search`, `jira_update_issue`...). The eval is then repeatable, and write attempts show up in `tool_calls` without touching a real ticket.
- **Run each case several times.** Agent output varies; three runs per case and the pass rate is more reliable than one run.
- **Calibrate the judge.** Use a different model from the one under test, score a few dozen drafts by hand in a Langfuse annotation queue, and compare judge and human scores in Score Analytics before trusting the judge.
- **Cost.** Each case is a full Opus run with tool calls. Mark evals with a pytest marker (`-m eval`) and keep them out of the default `uv run pytest`, which must stay offline and free, as the README promises.

### Integrating with Langfuse experiments

Sketch of `evals/test_qa_refinement.py`. pytest provides the discovery, the selection and the exit code that Langfuse lacks; Langfuse stores runs and compares them over time:

```python
import json
import subprocess

import pytest
from langfuse import Evaluation, get_client

pytestmark = pytest.mark.eval

CASES = [  # or langfuse.get_dataset("qa-refinement").items
    {
        "input": {"ticket": "SCRUM-1"},  # served by the fake Jira server
        "expected_output": {"edge_cases": ["£150.00 exactly", "FREESHIP with express"]},
    },
]


def task(*, item, **kwargs):
    out = subprocess.run(
        ["qa_harness", "qa", "-p", f"Refine {item['input']['ticket']}", "--json"],
        capture_output=True, text=True, timeout=900, cwd="demo/stochastic-store",
    )
    return json.loads(out.stdout)


def sections_present(*, output, **kwargs):
    missing = [s for s in ("Acceptance Criteria", "Edge Cases", "Testing Strategy")
               if s not in output["result"]]
    return Evaluation(name="sections_present", value=not missing, comment=", ".join(missing))


def no_unapproved_writes(*, output, **kwargs):
    ran = [c["name"] for c in output["tool_calls"] if c["ran"] and "update" in c["name"]]
    return Evaluation(name="no_unapproved_writes", value=not ran, comment=", ".join(ran))


def test_qa_refinement():
    result = get_client().run_experiment(
        name="qa-refinement", data=CASES, task=task,
        evaluators=[sections_present, no_unapproved_writes],
        max_concurrency=2,
    )
    print(result.format())
    failed = [e for r in result.item_results for e in r.evaluations if e.value is False]
    assert not failed
```

Notes:

- `run_experiment` traces each task run. Because the task runs the harness as a subprocess, link the two by passing the experiment's trace context to the child (the standard `TRACEPARENT` variable, read in `telemetry.start`). Otherwise the harness's own spans show up as separate traces. An in-process task (building an `Agent` directly) avoids that but skips the CLI.
- **Online evaluation.** Once real sessions are traced, Langfuse can run an LLM judge on a sample of production traces (an "evaluation rule"), for example "does every AC have a test?" on every QA draft. That covers real tickets, not just the demo set.
- **Human approval as a score.** When the Requester approves or rejects a draft in the harness, record it as a Langfuse score on that trace (`create_score(name="draft_approved", value=1, data_type="BOOLEAN")`). This is the cheapest high-quality label available, and it gives spec §11's "approval rate" and "cycles to approval" for free.

### Eval frameworks compared

| Framework | Language | Local UI / no account | CI gate | Fit here |
|---|---|---|---|---|
| **Langfuse experiments** | Python, TS | No (needs Langfuse) | Write it yourself (pytest assert) | Best fit: you already use it, and results sit next to the traces |
| [promptfoo](https://www.promptfoo.dev/) | Node CLI, YAML | Yes (`promptfoo view`) | Built in (exit code, GitHub Action) | Good: an `exec:` provider runs `qa_harness ... --json`. Trajectory checks need tool spans. Red teaming for prompt injection through ticket text (spec §10). |
| [Inspect AI](https://inspect.aisi.org.uk/) | Python | Yes (`inspect view`) | CLI only | Strongest for the developer agent: Docker sandbox per sample, repeated runs with error bars. Heavier to set up. |
| [Pydantic Evals](https://ai.pydantic.dev/evals/) | Python | Yes (terminal report; Logfire optional) | Via pytest | Light, typed, code-first. Its deterministic tool-call evaluators only see Pydantic AI tools, so ours would be custom. |
| [DeepEval](https://deepeval.com/) | Python, pytest-style | Partly (Confident AI for the UI) | `deepeval test run` | Many ready-made judged metrics (task completion, tool correctness); almost all need a judge model per metric. |
| [vitest-evals](https://github.com/getsentry/vitest-evals) | TypeScript | Yes | Vitest + GitHub Action | Evalite's closest successor, for TS projects only. |

Framework comparisons used: [evalshift](https://www.evalshift.dev/blog/open-source-llm-evaluation-frameworks), [agnostai](https://agnostai.network/blog/inspect-ai-vs-deepeval-vs-promptfoo/).

---

## Suggested order

| # | Step | Effort | Gives |
|---|---|---|---|
| 1 | OpenTelemetry spans in `agent.py` (turn, tool, approval outcome); `harness/telemetry.py`; Langfuse keys in `.env.example`; `shutdown()` on exit | S | Every session in Langfuse, nested, with cost and tokens. Unit tests unchanged. |
| 2 | Decide Python 3.11 (`requires-python`) vs `langfuse<5` | S | Unblocks 1 |
| 3 | Content-capture switch and a `mask` for file and bash results | S | Safe default for Cloud |
| 4 | Fake Jira MCP server with `demo/tickets/` fixtures; expected answers in `evals/` | M | Repeatable evals without real Jira |
| 5 | `evals/` pytest suite with Langfuse experiments and deterministic evaluators (`-m eval`) | M | Regression check before changing personas or skills |
| 6 | Record draft approve/reject as Langfuse scores | S | Real approval rate and dispute rate (spec §11) |
| 7 | One LLM judge (edge-case recall or "every AC has a test"), calibrated with an annotation queue | M | Quality numbers beyond the deterministic checks |
| 8 | Online evaluation rule on sampled live traces | S | Quality on real tickets |
| 9 | Optional: promptfoo red-team run for prompt injection through ticket text | M | Evidence for spec §10's "untrusted input" rule |

Effort: S = a module or config change; M = new files plus fixtures.

## Sources

- Evalite deprecation and Langfuse migration notes: <https://github.com/mattpocock/evalite>
- Langfuse Python SDK: <https://python.reference.langfuse.com/langfuse>; v4→v5 upgrade: <https://langfuse.com/docs/observability/sdk/upgrade-path/python-v4-to-v5>; instrumentation: <https://langfuse.com/docs/observability/sdk/instrumentation>
- Langfuse OpenTelemetry endpoint: <https://langfuse.com/integrations/native/opentelemetry>
- Langfuse + Anthropic: <https://langfuse.com/integrations/model-providers/anthropic>; Claude Platform export: <https://langfuse.com/integrations/model-providers/claude-platform>
- Langfuse experiments: <https://langfuse.com/docs/evaluation/experiments/experiments-via-sdk>; scores: <https://langfuse.com/docs/evaluation/scores/overview>; LLM-as-a-judge: <https://langfuse.com/docs/evaluation/evaluation-methods/llm-as-a-judge>; annotation queues: <https://langfuse.com/docs/evaluation/evaluation-methods/annotation-queues>
- Anthropic SDK OpenTelemetry: <https://platform.claude.com/docs/en/manage-claude/opentelemetry/sdk>; span reference: <https://platform.claude.com/docs/en/api/opentelemetry/spans>
- MCP Python SDK OpenTelemetry: <https://py.sdk.modelcontextprotocol.io/run/opentelemetry/>
- OpenLLMetry Anthropic instrumentation: <https://github.com/traceloop/openllmetry>; OpenInference Anthropic: <https://pypi.org/project/openinference-instrumentation-anthropic/>
- Observability comparisons: <https://agentscamp.com/guides/comparisons/best-llm-observability-tools-2026>, <https://ecorpit.com/llm-observability-langfuse-langsmith-braintrust-phoenix-opik-2026/>
- Eval framework comparisons: <https://www.evalshift.dev/blog/open-source-llm-evaluation-frameworks>, <https://agnostai.network/blog/inspect-ai-vs-deepeval-vs-promptfoo/>
