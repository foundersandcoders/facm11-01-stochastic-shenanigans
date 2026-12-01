# facm11-01-stochastic-shenanigans
FACM11 Stochastic Shenanigans, project 1

## Agent harness

A minimal agent loop on the Claude API (`claude-opus-5-5`). Prompt in, streamed output out, conversation history kept between turns. Tools are the built-in [file tools](#file-tools), plus optional [MCP integrations](#mcp-integrations).

```bash
uv tool install --editable .       # installs the `qa_harness` command globally
cp .env.example .env               # then put your key in .env
qa_harness qa                       # opens a conversation as the QA agent (/exit or Ctrl-D quits)
```

### Personas

The first argument picks the agent from the [spec](docs/specs/agent-harness-qa-refinement.md): `qa` (QA Refinement Agent) or `dev` (Developer Agent). Its system prompt is `harness/personas/<persona>/system_prompt.md`, followed by `harness/personas/shared.md`, which holds the rules every persona follows. Leave it out and a menu asks (type `1`, `2` or the name). In a conversation, `/use qa` or `/use dev` switches persona and starts a fresh conversation. One-shot mode (`-p`) needs the argument.

### Approving tool calls

Read-only tools (reading files, searching, getting issues) run straight away. A tool that can change data (create, comment, transition, delete...) shows its arguments and asks `Run this tool? [y/N]` first. A tool counts as read-only if its server marks it with `readOnlyHint` (mcp-atlassian does). Unmarked tools are classified by name, and anything unclear is treated as a write.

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

### Tracing

Every session writes a trace, so when an agent crashes or does something odd you can see what happened. The file is `~/.local/state/qa_harness/traces/<time>-<pid>-<persona>.jsonl` (set `QA_HARNESS_TRACE_DIR` to change the location), and the CLI prints its path on startup as `[trace] ...`. If the harness crashes it prints the path again, and the last `error` event in the file holds the full traceback.

It is JSON Lines, one event per line: `session_start`, `agent_start` (persona, skills, tool names), `turn_start` (your prompt), `model_response` (stop reason, token usage, duration, content), `tool_call` (name, arguments, result, error flag, duration), `turn_end`, `error` (where, type, message, traceback) and `session_end`. Each event is written straight away, so the file is complete up to the moment of a crash.

```bash
tail -f ~/.local/state/qa_harness/traces/<file>.jsonl | jq .        # watch a session live
jq 'select(.event == "error") | .traceback' -r <file>.jsonl          # why did it crash?
jq -c 'select(.event == "tool_call") | {name, is_error, duration_ms}' <file>.jsonl
qa_harness dev --no-trace                                            # don't write a trace
```

Old traces are deleted at startup, like Claude Code's `cleanupPeriodDays`: any trace not modified for more than `QA_HARNESS_TRACE_RETENTION_DAYS` days (default 30, minimum 1) is removed, and the CLI prints how many. This happens even with `--no-trace`.

Traces hold whole prompts, tool results and Jira content, so treat them like the conversation itself: they stay on your machine and are never committed.

Run the unit tests (no API key or network needed):

```bash
uv run pytest
```

## File tools

`harness/files.py` gives every persona `read_file`, `list_files`, `search_files`, `write_file` and `edit_file` over the folder `qa_harness` was started in. Writes need approval; paths outside that folder are refused. To keep an agent read-only: `--deny write_file --deny edit_file`.

### Protected files

Some files are refused outright, before the approval prompt, so answering `y` by mistake can't change them:

| Protected | Read | Write / edit |
|---|---|---|
| `.env`, `.env.*` at any depth (not `.env.example`) | **no**, and hidden from `list_files` / `search_files` | no |
| The harness itself (`harness/`: code, personas, skills and their scripts), wherever `qa_harness` is started from | yes | no |
| Any dotted file or folder and everything in it (`.gitignore`, `.git/`, `.github/`, `.claude/`, `.env.example`, ...) | yes | no |
| `pyproject.toml`, `uv.lock` at any depth | yes | no |
| Your own globs: `--protect 'docs/**'` (repeatable) | yes | no |

Checks use the real path, so `..` and symlinks don't get around them. The dotted rule only looks at the path inside the folder `qa_harness` was started in, so starting it inside a dotted folder (e.g. a worktree under `.claude/`) still works. The start-up line `[files] protected: ...` lists what's in force. This guards the file tools only. For a hard guarantee, run the harness as a user or in a container that can't write those paths or read `.env`.

## MCP integrations

The harness is an MCP client. Each integration is one module in `harness/mcp/` that defines `server()` and returns an `MCPServer` (or `None` when unconfigured). Modules are discovered automatically, so adding one means adding one file. Tools reach the model namespaced as `<server>__<tool>`.

| Module | Server (default) | Enabled by (set in `.env`) | Launch override |
|---|---|---|---|
| `jira.py` | `uvx mcp-atlassian` | OAuth (`ATLASSIAN_OAUTH_*`) or API token (`JIRA_URL`, `JIRA_USERNAME`, `JIRA_API_TOKEN`); see the module docstring | `JIRA_MCP_COMMAND` |
| `discord.py` | `npx -y mcp-discord` | `DISCORD_TOKEN` | `DISCORD_MCP_COMMAND` |

## Skills

Skills are task instructions the agent loads on demand. The system prompt lists each skill available to the persona (name and description only). The agent decides when a skill fits and calls the **`load_skill`** tool for its instructions, and **`load_template`** for a template the skill names. Both tools are read-only, so they run without approval.

Skills use the open [Agent Skills format](https://agentskills.io/specification). Each skill is a folder in `harness/skills/`, found automatically:

```
harness/skills/my-skill/
  SKILL.md             # required: YAML frontmatter + instructions
  scripts/             # optional Python scripts (checked, not run yet)
```

`SKILL.md` starts with YAML frontmatter. The harness's own fields go under `metadata`, which the spec reserves for this, so the skill stays valid for other tools too:

```
---
name: my-skill                     # required; must equal the folder name
description: What it does and when to use it   # required; at most 1,024 characters
metadata:
  assigned_roles: qa, dev          # optional; missing or empty = every persona
  assigned_scripts: check_markers  # optional; scripts/check_markers.py, in this order
  template: tickets                # optional; ONE folder under docs/templates/
---
<instructions>
```

The spec's other optional fields (`license`, `compatibility`, `allowed-tools`, and any other `metadata` keys such as `author` or `version`) are accepted. Metadata values must be strings, so quote numbers (`version: "1.0"`). Quote any value that contains `: `.

- **Names**: lowercase words joined by single hyphens, at most 50 characters (`jira-task`, `prepare-test-strategy`). The spec allows 64; we keep 50. Role names follow the same rule.
- **Lists**: items separated by a comma and one space (`qa, dev`).
- **Roles**: a skill is available when one of its roles exactly matches the chosen persona. Skills are re-read from disk whenever an agent is created (at start-up and on every `/use`).
- **Template**: names one folder under `docs/templates/`. Each `template.md` in it, directly or one sub-folder down, can be loaded by name, e.g. `tickets/story`. A missing folder triggers a warning; the skill still loads without it.
- **Scripts**: names without `.py`, from the skill's `scripts/` folder. A script that is missing or does not compile triggers a warning when the skill loads; the skill still loads without it.
- **Size**: at most 1,000 words per skill body, or `SKILLS_MAX_WORDS_SIZE` in `.env`.

Check skills before committing (CI runs the same check in `uv run pytest`):

```bash
uv run python -m harness.skills.validate
```

The start-up line `[skills] available: [...]` shows which skills the persona can load. `--deny 'load_*'` turns skill loading off. Included: `jira-create-ticket`, which asks for a name, a description, a type and a project, drafts the ticket from the matching template, and creates it after you confirm. Design: [docs/specs/skill-and-template-tools.md](docs/specs/skill-and-template-tools.md) and [docs/context-engineering.md](docs/context-engineering.md).

## Demo target codebase

`demo/stochastic-store/` is a dummy storefront (Vite + Express, with unit, API, e2e and accessibility tests) for demoing the harness against. See its README.
