# Proposal: slash-command UX and developer-only configuration

Status: **Part 1 (session, slash commands, `qa` entry point) is implemented. Part 2 (flag removal, tracker routing, config lockdown, dev mode) is still a proposal pending the open questions below.**

## The two problems

1. **Too much typing.** Today a user runs `uv run qa-harness refine PROJ-123 --server jira -v`, then uses `/save` and `/done` only *after* the first draft. The slash commands are already the nicer vocabulary, but they only exist halfway through a session.
2. **Too much power in the user's hands.** `--config`, `--provider`, `--model`, `--server`, `--out` and `-v` all let an end user change how the harness behaves. Provider, model, effort, which MCP servers are used, and what tools the model may call are developer decisions.

The fix for both is the same idea: **separate the two audiences.** Users get a tiny, session-based surface. Developers get a config file and a dev mode.

---

## Part 1: shorthand commands

### Option A (recommended): session-first, slash commands everywhere

Launch once, then everything is a slash command, including `/refine`.

```
$ qa
qa> /refine PROJ-123
Fetching ticket and drafting...
...draft...
qa> the reset link should also expire after first use     <- plain text = feedback
...revised draft...
qa> /save
qa> /done
```

Rules:
- A line starting with `/` is a command. Anything else is feedback to the current draft (or, with no draft yet, a hint to run `/refine`).
- `/refine` with no argument asks for the ticket.
- Commands only valid in some states say so ("Nothing to save yet. Run /refine first.").

Implementation sketch: one registry, one session object. The `/save` and `/done` handling currently inside `refine.py` moves out, so every command lives in one place and `/refine` becomes just another command.

```python
# src/qa_harness/commands.py
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

Handler = Callable[["Session", str], Awaitable[None]]

@dataclass(frozen=True)
class Command:
    name: str
    help: str
    run: Handler
    dev_only: bool = False

REGISTRY: dict[str, Command] = {}

def command(name: str, help: str, *, dev_only: bool = False):
    def deco(fn: Handler) -> Handler:
        REGISTRY[name] = Command(name, help, fn, dev_only)
        return fn
    return deco

@command("refine", "Refine a ticket: /refine PROJ-123")
async def refine_cmd(s: "Session", arg: str) -> None:
    ticket = arg or await s.ask("Ticket ID or URL: ")
    await s.start_refinement(ticket)

@command("save", "Save the current draft: /save [path]")
async def save_cmd(s: "Session", arg: str) -> None:
    if not s.draft:
        return s.say("Nothing to save yet. Run /refine first.")
    s.say(f"Saved to {s.save(arg or None)}")

@command("done", "Save and exit")
async def done_cmd(s: "Session", arg: str) -> None:
    if s.draft:
        s.save(None)
    s.running = False
```

```python
# src/qa_harness/session.py  (the REPL)
class Session:
    async def run(self) -> None:
        self.say("Type /help for commands. Ctrl-D to exit.")
        while self.running:
            line = await self.ask("qa> ")
            if line is None:
                break
            line = line.strip()
            if not line:
                continue
            if line.startswith("/"):
                name, _, arg = line[1:].partition(" ")
                cmd = REGISTRY.get(name)
                if cmd is None or (cmd.dev_only and not self.dev_mode):
                    self.say(f"Unknown command /{name}. Try /help.")
                else:
                    await cmd.run(self, arg.strip())
            elif self.draft:
                await self.revise(line)      # feedback on the current draft
            else:
                self.say("Start with /refine <ticket>.")
```

Optional polish: [`prompt_toolkit`](https://python-prompt-toolkit.readthedocs.io/) gives tab-completion of `/ref<TAB>` and history. The stdlib `readline` gives history only. Suggest starting with stdlib and adding prompt_toolkit later if people want completion.

### Option B: keep one-shot subcommands, but shorter

`qa refine PROJ-123` for scripts and quick use, sharing the same registry (it just runs `/refine PROJ-123` and, if interactive, continues into the session). Cheap to add on top of A, so I would keep it.

### Option C (not recommended): free-form natural language only

"refine PROJ-123 please" routed by the model. It is friendlier but costs a model call per command, is non-deterministic, and hides what the harness can do. Slash commands are explicit, which suits a harness meant for learning how the pieces work.

### Shorter name, no `uv run`

```toml
# pyproject.toml
[project.scripts]
qa = "qa_harness.cli:main"
qa-harness = "qa_harness.cli:main"   # keep the long name as an alias
```

```bash
uv tool install .      # puts `qa` on PATH; no `uv run` prefix
```

---

## Part 2: developer-only configuration

### The principle

| Audience | Can do | How |
|---|---|---|
| **User** | Run commands, give feedback, choose a ticket | `qa`, then slash commands. **No flags** other than `--help` and `--version`. |
| **Developer** | Pick provider/model/effort, MCP servers, tool policy, tracing, prompts | Config file, plus a dev mode |

### Change 1: remove the user-facing flags

| Flag today | Proposed | Where it goes instead |
|---|---|---|
| `--config` | removed | fixed lookup path (below); `QA_HARNESS_CONFIG` env var for devs |
| `--provider`, `--model` | removed | `[llm]` in config |
| `--server` | removed | routed automatically (below) |
| `--out` | removed | `output_dir` in config; `/save [path]` still lets a user pick a path for their own copy |
| `-v / --verbose` | dev only | `/trace` command (dev mode) |
| `--no-interactive` | keep as `qa refine PROJ-123 --once`? | open question 3 |

### Change 2: the tracker is chosen by the developer, not typed by the user

Today `--server` is needed whenever several servers are configured. Instead, resolve it from the ticket, using rules the developer writes:

```toml
# qa-harness.toml (developer-owned)
default_server = "jira"

[mcp.jira]
command = "npx"
args = ["-y", "mcp-remote", "https://mcp.atlassian.com/v1/sse"]
match = ["^[A-Z][A-Z0-9]+-\\d+$", "atlassian\\.net"]   # key shape or URL host

[mcp.linear]
command = "npx"
args = ["-y", "mcp-remote", "https://mcp.linear.app/mcp"]
match = ["linear\\.app"]
```

```python
def route(cfg: Config, ticket: str) -> McpServerConfig:
    for s in cfg.servers.values():
        if any(re.search(p, ticket) for p in s.match):
            return s
    if cfg.default_server:
        return cfg.servers[cfg.default_server]
    raise ConfigError(f"No tracker is configured for {ticket!r}.")
```

Caveat: Jira and Linear keys look alike (`ABC-123`), so key-shape matching alone is ambiguous when both are configured. Most teams use one tracker, in which case `default_server` is all that is needed. URLs always route correctly.

### Change 3: dev mode gates the sharp tools

```python
# src/qa_harness/devmode.py
import os

def dev_mode() -> bool:
    return os.environ.get("QA_DEV") == "1"
```

Dev-only commands, hidden from `/help` unless `QA_DEV=1`:

```python
@command("trace", "Toggle step-by-step loop tracing", dev_only=True)
async def trace_cmd(s, arg):
    s.tracing = not s.tracing
    s.say(f"trace {'on' if s.tracing else 'off'}")

@command("context", "Print exactly what the model sees", dev_only=True)
async def context_cmd(s, arg):
    s.say(s.ctx.render_system())
    for m in s.ctx.messages:
        s.say(f"[{m.role}] {m.text[:200]}")

@command("tools", "List MCP tools exposed to the model", dev_only=True)
async def tools_cmd(s, arg):
    ...
```

`/trace` and `/context` also double as learning aids for the context and loop concepts this project exists to teach.

### Change 4: narrow where config is read from

Currently `./qa-harness.toml` in the current directory wins, so anyone can drop a file in a project and change the model or widen tool access. Proposed lookup order:

1. `QA_HARNESS_CONFIG` env var (developers and CI)
2. `~/.config/qa-harness/config.toml` (the install's config)

No working-directory lookup.

### Be clear about what this does and does not enforce

This is **a guard rail, not a security boundary.** A user who can run the program can still set `QA_DEV=1`, set `QA_HARNESS_CONFIG`, or edit their own `~/.config` file. That is fine for "keep the user surface small and uncluttered". It is not fine if the goal is "a user must not be able to widen tool access".

If it must be enforced, the realistic options are:
- **Distribute the config with the install** (baked into the package, or an admin-owned read-only path such as `/etc/qa-harness/config.toml`, checked first and not overridable).
- **Enforce limits server-side** where they matter. For example, give the harness an MCP token with only read scopes, so write access is impossible regardless of local config. The existing read-only tool default is a second layer, not the only one.

---

## Suggested phasing

1. Session REPL, command registry, `/refine` + move `/save` `/done` `/help` into it; add `qa` entry point. *(Part 1, Option A + B)*
2. Strip user flags; tracker routing; narrow config lookup. *(Part 2, changes 1, 2, 4)*
3. Dev mode with `/trace`, `/context`, `/tools`. *(Part 2, change 3)*

Each step is independently shippable and keeps the existing tests meaningful. Tests that call `refine.refine(...)` would move to drive `Session` with a scripted `ask`.

## Open questions

1. **Distribution:** will users install this themselves (`uv tool install`) or is it run from a shared/managed install? This decides whether the soft guard is enough or the config must be locked down.
2. **Tracker routing:** one tracker per team (just `default_server`) or both Jira and Linear in the same install?
3. **One-shot mode:** do you need non-interactive runs (scripts or CI), and if so is `qa refine PROJ-123 --once` an acceptable single flag?
4. **`/save [path]`:** is a user choosing their own output path acceptable, or should output location be fully fixed by config?
5. **Completion:** is tab-completion of slash commands worth adding `prompt_toolkit` as a dependency?
