# qa-harness

A deliberately small agentic harness for QA work, built to make the moving parts visible: **context**, the **agentic loop**, and (later) **guides** and **sensors**.

First use case: pull a ticket from Jira or Linear over MCP, then refine its acceptance criteria and testing strategy *with you*, interactively.

## Quick start

```bash
uv sync
cp qa-harness.example.toml qa-harness.toml   # pick/edit your MCP server
export ANTHROPIC_API_KEY=...                 # or: ant auth login

uv tool install .                            # puts `qa` on your PATH (or prefix commands with `uv run`)
qa                                           # start a session
```

Everything happens inside the session with slash commands:

```
qa> /refine PROJ-123          fetch the ticket and print a draft (understanding, open questions,
                              acceptance criteria, test strategy)
qa> the reset link should also expire after first use     <- any other text is feedback; the draft is revised
qa> /save                     write the draft to qa-output/PROJ-123.md   (/save <path> for elsewhere)
qa> /done                     save and exit        (/quit exits, asking first if unsaved; /help lists all)
```

Ctrl-D behaves like `/done`. The model and tracker connect on the first `/refine`, so `qa` starts instantly.

Shortcuts: `qa refine PROJ-123` starts a session already refining that ticket (`--no-interactive` prints and saves one draft, then exits); `qa tools` shows which MCP tools the model would get. `-v` traces every loop step (model calls, tool calls, token counts) on stderr. `qa-harness` also works as the command name.

The tracker is **read-only by default**: only MCP tools annotated `readOnlyHint` are exposed. Widen per server in the config (`expose`, `allow`, `deny`). Nothing is written back to the tracker; the draft is saved as markdown.

## Layout

| Path | Role |
|---|---|
| `src/qa_harness/loop.py` | The agentic loop, `Context`, and the `Guide` / `Sensor` seams |
| `src/qa_harness/llm/` | Provider-neutral types + adapters (`anthropic.py`) |
| `src/qa_harness/mcp_tools.py` | MCP client: connects to servers, filters and routes tools |
| `src/qa_harness/session.py` | The interactive session: connections, current draft, REPL |
| `src/qa_harness/commands.py` | Slash commands (`/refine`, `/save`, ...); add one by writing a decorated function |
| `src/qa_harness/refine.py` | Refinement helpers (prompt loading, output paths) |
| `src/qa_harness/prompts/refine.md` | The system prompt (edit this to change behaviour) |
| `src/qa_harness/cli.py`, `config.py` | CLI and TOML config |

See [docs/CONCEPTS.md](docs/CONCEPTS.md) for how these map onto the concepts above, and how to add a provider.

## Development

```bash
uv run pytest
```

Tests use a scripted fake LLM and a real stdio MCP server (`tests/fake_tracker.py`), so they need no network or credentials. The Claude adapter is covered offline; it has not been exercised against the live API in CI.
