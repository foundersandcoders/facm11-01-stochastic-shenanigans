# qa-harness

A deliberately small agentic harness for QA work, built to make the moving parts visible: **context**, the **agentic loop**, and (later) **guides** and **sensors**.

First use case: pull a ticket from Jira or Linear over MCP, then refine its acceptance criteria and testing strategy *with you*, interactively.

## Quick start

```bash
uv sync
cp qa-harness.example.toml qa-harness.toml   # pick/edit your MCP server
export ANTHROPIC_API_KEY=...                 # or: ant auth login

uv run qa-harness tools                      # what the model will be allowed to call
uv run qa-harness refine PROJ-123 --server jira -v
```

`refine` fetches the ticket, prints a draft (understanding, open questions, acceptance criteria, test strategy), then drops into a prompt:

```
> the reset link should also expire after first use     <- any text = feedback, the draft is revised
> /save            write current draft to qa-output/PROJ-123.md
> /done            save and exit        (/quit exits without saving, /help lists commands)
```

Use `-v` to trace every loop step (model calls, tool calls, token counts) on stderr. Use `--no-interactive` for a one-shot draft.

The tracker is **read-only by default**: only MCP tools annotated `readOnlyHint` are exposed. Widen per server in the config (`expose`, `allow`, `deny`). Nothing is written back to the tracker; the draft is saved as markdown.

## Layout

| Path | Role |
|---|---|
| `src/qa_harness/loop.py` | The agentic loop, `Context`, and the `Guide` / `Sensor` seams |
| `src/qa_harness/llm/` | Provider-neutral types + adapters (`anthropic.py`) |
| `src/qa_harness/mcp_tools.py` | MCP client: connects to servers, filters and routes tools |
| `src/qa_harness/refine.py` | The ticket-refinement workflow and its feedback REPL |
| `src/qa_harness/prompts/refine.md` | The system prompt (edit this to change behaviour) |
| `src/qa_harness/cli.py`, `config.py` | CLI and TOML config |

See [docs/CONCEPTS.md](docs/CONCEPTS.md) for how these map onto the concepts above, and how to add a provider.

## Development

```bash
uv run pytest
```

Tests use a scripted fake LLM and a real stdio MCP server (`tests/fake_tracker.py`), so they need no network or credentials. The Claude adapter is covered offline; it has not been exercised against the live API in CI.
