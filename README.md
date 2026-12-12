# facm11-01-stochastic-shenanigans
FACM11 Stochastic Shenanigans, project 1

## Agent harness

A minimal agent loop on the Claude API (`claude-opus-5-5`). Prompt in, streamed output out, conversation history kept between turns. Tools are the built-in [file tools](#file-tools) and [bash tool](#bash-tool), plus optional [MCP integrations](#mcp-integrations).

```bash
uv tool install --editable .       # installs the `qa_harness` command globally
cp .env.example .env               # then put your key in .env
qa_harness qa                       # opens a conversation as the QA agent (/exit or Ctrl-D quits)
```

### Personas

The first argument picks the agent from the [spec](docs/specs/agent-harness-qa-refinement.md): `qa` (shown as Quality Assurance; the spec's QA Refinement Agent) or `dev` (shown as Software Engineering; the Developer Agent). Its system prompt is `harness/personas/<persona>/system_prompt.md`, followed by `harness/personas/shared.md`, which holds the rules every persona follows. Leave it out and a menu asks (type `1`, `2` or the name). In a conversation, `/use` opens the persona picker, and `/use qa` or `/use dev` switches directly; either way you get a fresh conversation and a freshly drawn screen. One-shot mode (`-p`) needs the argument.

### Approving tool calls

Read-only tools (reading files, searching, getting issues) run straight away. A tool that can change data (create, comment, transition, delete...) is described in plain English (e.g. "Update STOS-9 in Jira · Issue type: Bug") and needs your `y` first; delete-style actions need `yes` typed in full. Press `d` to see the raw call. The wording lives in `harness/approvals.yaml`. A tool counts as read-only if its server marks it with `readOnlyHint` (mcp-atlassian does). Unmarked tools are classified by name, and anything unclear is treated as a write.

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

### Terminal styling

The CLI uses a colour theme. The default, `sandstorm`, gives interactive sessions an easy-to-read light window (warm neutrals with gold borders and green highlights), and restores your terminal's colours on exit. For a dark look, use `--theme deep-blue`. Styling switches itself off when output isn't a terminal (pipes, CI, log files).

```bash
qa_harness qa --theme my-theme.yaml   # another theme (or QA_HARNESS_THEME=...)
qa_harness qa --plain                 # no styling at all
NO_COLOR=1 qa_harness qa              # no colours, also covers --help
```

In a terminal you get a centred "Loading QA Harness..." screen while your tools connect, an arrow-key persona picker, a welcome panel, formatted answers with a spinner, and approvals in plain English (`d` shows the raw call; delete-style actions need `yes` typed in full). `--verbose` adds technical startup details. When the answer isn't going to a terminal, it's plain text, so `--json` and pipes are unaffected. To make your own theme, which can be as small as one line, see [docs/cli-styling.md](docs/cli-styling.md).

### Open terminals straight into QA Harness

On the team box, every terminal opened inside the repo (the root or any worktree) can start QA Harness by itself, in any terminal app: Cursor, VS Code, Windows Terminal over SSH, and so on.

1. Straight away, the window switches to the theme's colours (cream by default), and "Loading QA Harness..." appears centred.
2. `qa_harness` starts behind it and connects your tools. The loading screen stays at least 2 seconds.
3. The role picker appears. After `/exit` (or Ctrl-D) you're at a normal prompt in your own colours; typing `qa_harness` starts it the same way again (cleared, loading screen, role picker).

Install it once per box. It adds a marked block to `~/.bashrc` and keeps a backup as `~/.bashrc.qa-harness.bak`:

```bash
cd /workspace
git pull
uv sync                              # the hook starts qa_harness from this checkout's .venv
scripts/install-terminal-theme.sh    # --remove undoes it
```

Then open a new terminal in the repo. Everyone on the box logs in as `dev`, so this applies to the whole team's terminals. Scripts, CI and agents' commands aren't affected.

| Per terminal | Effect |
|---|---|
| `QA_HARNESS_AUTOSTART=off` | Colours only; `qa_harness` doesn't start |
| `QA_HARNESS_TERMINAL_THEME=off` | Leave this terminal alone completely |

The `~/.bashrc` block points at the checkout you ran the installer from. If you installed it from a worktree before merging, re-run the commands above from `/workspace` once the change is on `main`, then you can delete the worktree. Details: [docs/cli-styling.md](docs/cli-styling.md#terminals-open-straight-into-qa-harness).

### Server logs

MCP servers' stderr (startup banners, tracebacks) goes to `~/.local/state/qa_harness/logs/mcp-<server>.log` rather than the terminal. Set `QA_HARNESS_LOG_DIR` to change the location. The CLI prints the path on startup.

### Tracing

Every session writes a JSON Lines trace (prompts, model responses, tool calls, errors with tracebacks) to `~/.local/state/qa_harness/traces/`, or `QA_HARNESS_TRACE_DIR`. The CLI prints the file's path on startup, and again if it crashes. `--no-trace` turns it off. Event types are listed in `harness/trace.py`.

```bash
jq -r 'select(.event == "error") | .traceback' <file>.jsonl   # why did it crash?
```

Like Claude Code's `cleanupPeriodDays`, traces older than `QA_HARNESS_TRACE_RETENTION_DAYS` (default 30) are deleted at startup. Traces hold prompts, tool results and Jira content; they stay on your machine.

### Cache

Slow or rate-limited lookups are cached on disk, so asking again costs nothing: read-only docs tools that an MCP server marks as cacheable (its `cache` field, e.g. Context7), and adapter results such as pairwise tables and mutation runs. Entries are JSON files in `~/.cache/qa_harness/cache/` (or `QA_HARNESS_CACHE_DIR`), each recording what produced it; any of them can be deleted by hand. Tracker reads and writes, evals and errors are never cached. Expired entries are deleted at startup, and a trace's `tool_call` events say `cached: true` when the result came from the cache.

```bash
uv run python -m harness.cache seed    # reuse lookups from earlier sessions' traces
uv run python -m harness.cache clear   # delete every entry
QA_HARNESS_CACHE=off uv run qa_harness # run without the cache
```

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

## Bash tool

`harness/shell.py` gives every persona a `bash` tool that runs a command in the folder `qa_harness` was started in. It works like [Pi](https://github.com/earendil-works/pi)'s plan mode: an allowlist of read-only commands runs freely and everything else needs approval.

| Command | What happens |
|---|---|
| Read-only git, written plainly: `git status`, `diff`, `log`, `show`, `blame`, `ls-files`, `rev-parse`, `merge-base`, `shortlog`, `describe`, `branch` (listing only) | Runs at once, with no approval. It is split with `shlex` and run as `git --no-pager ...` **without a shell**, so it cannot chain other commands. |
| The same with shell syntax (`\|`, `;`, `&&`, `>`, `$(...)`, backticks), git options that write files or run programs (`--output`, `--ext-diff`, `--no-index`, `-O`), or global options (`git -C`, `git -c`) | Asks first, like any other command. |
| Anything else (`uv run pytest`, `npm test`, `ls`...) | Asks first, then runs in `bash -c`. |
| git commands that change history, the index, the working tree or a remote (`commit`, `push`, `pull`, `merge`, `rebase`, `reset`, `checkout`, `switch`, `restore`, `stash`, `add`, `rm`, `clean`, `branch -D`...) | **Refused**, before the prompt and even with `--yolo` or `--allow bash`. The personas never commit or push. |
| Anything that names a `.env` secret file (`cat .env`, `git show HEAD:.env`) | **Refused**, like the file tools. |

Every command runs with stdin closed, a 2-minute timeout (the agent can ask for up to 10 minutes), and output trimmed to 30,000 characters. Its environment drops every variable set in `.env` and every variable whose name looks secret (`*KEY*`, `*TOKEN*`, `*SECRET*`, `*PASSWORD*`, `*AUTH*`...), so `env` can't print your API keys.

The refusals stop mistakes, but they **are not a security boundary**. An approved `sh -c "..."`, a script or an alias can get around them. An approved command can also write any file, including files the file tools protect. Read each command before you answer `y`. To take the tool away: `--deny bash`. For a hard guarantee, run the harness in a container.

## MCP integrations

The harness is an MCP client. Each integration is one module in `harness/mcp/` that defines `server()` and returns an `MCPServer` (or `None` when unconfigured). Modules are discovered automatically, so adding one means adding one file. Tools reach the model namespaced as `<server>__<tool>`. A server can also declare `cache` (tools whose results may be cached, and for how many days) and `docs` (Context7 ids for the service it wraps).

| Module | Server (default) | Enabled by (set in `.env`) | Launch override |
|---|---|---|---|
| `jira.py` | `uvx mcp-atlassian` | OAuth (`ATLASSIAN_OAUTH_*`) or API token (`JIRA_URL`, `JIRA_USERNAME`, `JIRA_API_TOKEN`); see the module docstring | `JIRA_MCP_COMMAND` |
| `discord.py` | `npx -y mcp-discord` | `DISCORD_TOKEN` | `DISCORD_MCP_COMMAND` |
| `context7.py` | `npx -y @upstash/context7-mcp@4.9.9` | `CONTEXT7_API_KEY` ([free account](https://context7.com/dashboard)) | `CONTEXT7_MCP_COMMAND` |

### New integrations

When a persona starts (or after `/use`), the harness compares `package.json` and `pyproject.toml` with the base branch (`main`), along with the project's MCP configs (`.mcp.json`, `.cursor/mcp.json`, `.vscode/mcp.json`) and its own MCP servers. Anything new (an added package, a major upgrade, a new server) is listed in the Session box and in a short note with the first prompt, asking the agent to check its docs with the `docs-lookup` skill. Packages go to the developer persona only; MCP servers to both. Each item is announced once per project, then remembered in `~/.local/state/qa_harness/seen-integrations.json`. `QA_HARNESS_DOCS_PREWARM=1` also resolves their Context7 library ids at start-up (this spends Context7 calls).

## Skills

Skills are task instructions the agent loads on demand. The system prompt lists each skill available to the persona (name and description only). The agent decides when a skill fits and calls the **`load_skill`** tool for its instructions, **`load_template`** for a template the skill names, and **`load_reference`** for a reference document the skill names (only after loading that skill). All three are read-only, so they run without approval.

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
  references: gherkin/rule, invest # optional; names under docs/reference/
---
<instructions>
```

The spec's other optional fields (`license`, `compatibility`, `allowed-tools`, and any other `metadata` keys such as `author` or `version`) are accepted. Metadata values must be strings, so quote numbers (`version: "1.0"`). Quote any value that contains `: `.

- **Names**: lowercase words joined by single hyphens, at most 50 characters (`jira-task`, `prepare-test-strategy`). The spec allows 64; we keep 50. Role names follow the same rule.
- **Lists**: items separated by a comma and one space (`qa, dev`).
- **Roles**: a skill is available when one of its roles exactly matches the chosen persona. Skills are re-read from disk whenever an agent is created (at start-up and on every `/use`).
- **Template**: names one folder under `docs/templates/`. Each `template.md` in it, directly or one sub-folder down, can be loaded by name, e.g. `tickets/story`. A missing folder triggers a warning; the skill still loads without it.
- **References**: names under `docs/reference/` without `.md`: a folder (`gherkin`, every file in it) or one file (`gherkin/rule`). See [docs/reference/README.md](docs/reference/README.md) for the sources and their licences. A name that matches nothing triggers a warning; the skill still loads without it.
- **Scripts**: names without `.py`, from the skill's `scripts/` folder. A script that is missing or does not compile triggers a warning when the skill loads; the skill still loads without it.
- **Size**: at most 1,000 words per skill body, or `SKILLS_MAX_WORDS_SIZE` in `.env`.

Check skills before committing (CI runs the same check in `uv run pytest`):

```bash
uv run python -m harness.skills.validate
```

The start-up line `[skills] available: [...]` shows which skills the persona can load. `--deny 'load_*'` turns skill loading off. Included: `jira-create-ticket`, which asks for a name, a description, a type and a project, drafts the ticket from the matching template, and creates it after you confirm. Design: [docs/specs/skill-and-template-tools.md](docs/specs/skill-and-template-tools.md) and [docs/context-engineering.md](docs/context-engineering.md).

## Demo target codebase

`demo/stochastic-store/` is a dummy storefront (Vite + Express, with unit, API, e2e and accessibility tests) for demoing the harness against. See its README.
