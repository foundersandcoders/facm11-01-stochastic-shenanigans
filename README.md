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

## Skills

Skills are task instructions loaded into the agent's system prompt for the chosen persona. Each one is a folder in `harness/skills/`, found automatically:

```
harness/skills/jira-ticket/
  jira-ticket.md       # required, same name as the folder
  tools/               # optional Python scripts (checked, not run yet)
```

`<name>.md` starts with a header:

```
---
description: One line on what the skill does
assigned_roles: qa, dev          # optional; missing or empty = every persona
assigned_tools: check_markers    # optional; tools/check_markers.py, in this order
---
<instructions>
```

- **Names**: lowercase words joined by single hyphens, at most 50 characters (`jira-task`, `prepare-test-strategy`). Role names follow the same rule.
- **Lists**: items separated by a comma and one space (`qa, dev`).
- **Roles**: a skill loads when one of its roles exactly matches the chosen persona. Skills are added after the persona prompt and re-read from disk whenever an agent is created (at start-up and on every `/use`).
- **Tools**: script names without `.py`. A tool that is missing or does not compile triggers a warning when the skill loads; the skill still loads without it.
- **Size**: at most 1,000 words per skill body, or `SKILLS_MAX_WORDS_SIZE` in `.env`.

Check skills before committing (CI runs the same check in `uv run pytest`):

```bash
uv run python -m harness.skills.validate
```

The start-up line `[skills] loaded: [...]` shows which skills the persona got. Why skills sit where they do in the prompt: [docs/context-engineering.md](docs/context-engineering.md).

## Demo target codebase

`demo/stochastic-store/` is a dummy storefront (Vite + Express, with unit, API, e2e and accessibility tests) for demoing the harness against. See its README.
