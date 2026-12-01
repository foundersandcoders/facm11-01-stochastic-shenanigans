# facm11-01-stochastic-shenanigans
FACM11 Stochastic Shenanigans, project 1

## Agent harness

A minimal agent loop on the Claude API (`claude-opus-5-5`). Prompt in, streamed output out, conversation history kept between turns. Tools come from optional [MCP integrations](#mcp-integrations).

```bash
uv tool install --editable .       # installs the `qa_harness` command globally
cp .env.example .env               # then put your key in .env
qa_harness qa                       # opens a conversation as the QA agent (/exit or Ctrl-D quits)
```

### Personas

The first argument picks the agent from the [spec](docs/specs/agent-harness-qa-refinement.md): `qa` (QA Refinement Agent) or `dev` (Developer Agent). Its system prompt is `harness/personas/<persona>/system_prompt.md`, followed by `harness/personas/shared.md`, which holds the rules every persona follows. Leave it out and a menu asks (type `1`, `2` or the name). In a conversation, `/use qa` or `/use dev` switches persona and starts a fresh conversation. One-shot mode (`-p`) needs the argument.

In a colour terminal the conversation opens with a header showing the persona's pixel art, its name and the model. The art lives in `harness/personas/<persona>/avatar.txt`: a legend of `X = #rrggbb` colours, then a grid of those letters (`.` is see-through). When stderr is piped or `NO_COLOR` is set you get a plain `[persona]` line instead.

### Approving tool calls

Read-only tools (searching, getting issues) run straight away. A tool that can change data (create, comment, transition, delete...) shows its arguments and asks `Run this tool? [y/N]` first. A tool counts as read-only if its server marks it with `readOnlyHint` (mcp-atlassian does). Unmarked tools are classified by name, and anything unclear is treated as a write.

```bash
qa_harness qa --allow 'jira__jira_add_comment'   # run this tool without asking (fnmatch glob, repeatable)
qa_harness qa --deny 'jira__jira_delete_issue'   # hide it from the model entirely (beats --allow/--yolo)
qa_harness qa --yolo                             # run everything without asking
```

### One-shot mode (scripts and CI)

```bash
qa_harness qa -p "summarise SCRUM-2"              # print the answer and exit
echo "summarise SCRUM-2" | qa_harness qa -p -     # prompt from stdin
qa_harness qa -p "summarise SCRUM-2" --json       # {"result", "stop_reason", "tool_calls"} on stdout
```

Nobody is there to approve writes in one-shot mode, so they are refused unless `--allow` or `--yolo` permits them. The model is told which flag would allow them.

Exit codes: `0` done, `1` error (config or API), `2` bad usage, `3` the agent stopped before finishing (`max_tokens`, `max_steps`, ...).

### Server logs

MCP servers' stderr (startup banners, tracebacks) goes to `~/.local/state/qa_harness/logs/mcp-<server>.log` rather than the terminal. Set `QA_HARNESS_LOG_DIR` to change the location. The CLI prints the path on startup.

Run the unit tests (no API key or network needed):

```bash
uv run pytest
```

## MCP integrations

The harness is an MCP client. Each integration is one module in `harness/mcp/` that defines `server()` and returns an `MCPServer` (or `None` when unconfigured). Modules are discovered automatically, so adding one means adding one file. Tools reach the model namespaced as `<server>__<tool>`.

| Module | Server (default) | Enabled by (set in `.env`) | Launch override |
|---|---|---|---|
| `jira.py` | `uvx mcp-atlassian` | OAuth (`ATLASSIAN_OAUTH_*`) or API token (`JIRA_URL`, `JIRA_USERNAME`, `JIRA_API_TOKEN`); see the module docstring | `JIRA_MCP_COMMAND` |
| `discord.py` | `npx -y mcp-discord` | `DISCORD_TOKEN` | `DISCORD_MCP_COMMAND` |

## Demo target codebase

`demo/stochastic-store/` is a dummy storefront (Vite + Express, with unit, API, e2e and accessibility tests) for demoing the harness against. See its README.
