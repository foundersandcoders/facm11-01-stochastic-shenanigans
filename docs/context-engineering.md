# Context engineering for the harness

| | |
|---|---|
| **Ticket** | STOS-5 (step 5: research before implementation) |
| **Status** | Approved 2026-12-01, with changes to decisions 1 and 3 (see Decisions) |
| **Applies to** | `harness/agent.py`, the skills layer (`harness/skills/`), MCP tools |

## Why this matters

Every request the harness sends repeats the whole context: tool definitions, system prompt, and the full conversation so far. Anything we put there costs tokens on every model call, including every step of a tool loop (up to `MAX_STEPS = 25` per prompt). More text is also not free in quality terms: instructions the model does not need compete for attention with the ones it does. The goal is to keep the always-present context **small, stable, and relevant**, and to load detail only when the task calls for it.

## How a request is built (and cached)

The Claude API renders a request in a fixed order:

```
tools  ->  system  ->  messages (oldest -> newest)
```

Prompt caching is a **prefix match** on that rendered sequence. A cache breakpoint stores everything up to it; the next request reads it back only if every byte before the breakpoint is identical. One changed byte invalidates the cache from that point onwards.

Facts that shape our design (model `claude-opus-5-5`):

| Fact | Consequence for us |
|---|---|
| Cache reads cost ~0.05x the input price; writes cost 1.25x (5-minute TTL) | Anything stable and repeated (tools, system prompt, skills) should sit inside a cached prefix. |
| Minimum cacheable prefix is 512 tokens | Our prefix already clears this: the Jira MCP server alone exposes ~60 tool definitions. |
| Max 4 breakpoints per request | One explicit breakpoint after the skills, plus automatic caching for the conversation tail, is enough. |
| A cache entry lives 5 minutes from the start of the last request that used it | Interactive sessions with replies a few minutes apart stay warm without the 1-hour TTL. |
| Changing `system` mid-session makes the cache miss for everything after it (see below) | Skills are loaded when a persona is chosen and re-loaded only when the persona actually changes. |

### Why `system` must not change mid-session

The API keeps no state between calls, so the harness re-sends everything each time:

```
call 1:  [tools][system][user1]
call 2:  [tools][system][user1][reply1][user2]
call 3:  [tools][system][user1][reply1][user2][reply2][user3]
```

The cache reuses the longest unchanged prefix. On call 3, everything up to `[user2]` matches call 2, so only `[reply2][user3]` is processed at full price.

`system` sits near the front. If it changes partway through (say a skill is added at turn 10), nothing after it matches any more, and the whole conversation is processed at full price again on that call and every later step:

```
call 10: [tools][system*][user1][reply1] ... [user10]
                 ^ changed here: cache miss from this point on
```

If something genuinely has to change mid-session (for example a future role switch), add it **at the end** as a system message (`{"role": "system", ...}` appended to `messages`). The front stays identical and the cache still hits:

```
call 10: [tools][system][user1] ... [user10][system: "now also use skill X"]
                                             ^ appended: cache still hits
```

**The one deliberate exception: changing persona.** When the user picks a different persona, the old persona's skills must go away, and appending can only add, never remove. So a persona change *replaces* the skills in `system` and keeps the conversation history. That costs one full-price call (the history is reprocessed once), after which caching resumes on the new prefix. Persona changes are rare, so this is cheap overall. Choosing the same persona again is a no-op and does not touch `system`.

## Recommendations

### 1. Put skills in the system prompt, refreshed on persona choice

Skills are operator instructions ("how to write a Jira ticket"), not user input, so they belong in `system`, not in the first user message. They are loaded from the file system each time a persona is chosen or changed (a refresh), and stay fixed in between. That makes `tools + system` a stable prefix that every turn and every tool-loop step can read from cache. Because a refresh re-reads the files, edits to a skill on disk are picked up at the next persona change.

*As built:* STOS-6 (merged alongside this work) starts a **fresh agent and conversation** for every persona choice, including `/use`. The refresh is therefore simply "build the system prompt when the agent is created"; no history is carried across, so the exception above (replacing `system` mid-conversation) never happens in practice.

### 2. Order from most stable to least stable

```
tools           (MCP definitions; stable for a session)
system:
  base prompt   (fixed text for the harness)
  role prompt   (fixed per role)
  skills        (sorted by name)    <- explicit cache_control breakpoint here
messages        (growing)           <- automatic caching (top-level cache_control)
```

Rules that keep this prefix byte-stable:

- **No volatile values above the breakpoint.** No timestamps, user names, ticket keys, random IDs, or "today is ..." in `system`. If the model needs the date or a ticket key, it goes in a message.
- **Deterministic ordering.** Skills are rendered sorted by name. Tool definitions come from MCP servers in discovery order (alphabetical module names, then each server's own listing order), which is stable in practice. Sorting them would make it guaranteed; that is a separate follow-up, not part of STOS-5.
- **Same bytes every time.** Read skill files as UTF-8, strip trailing whitespace, join with a fixed separator. Do not reformat at load time in ways that depend on the environment.
- **Do not change the tool set mid-session.** `--deny` and approval settings are fixed at startup, which is already the case.

### 3. Load only what the role needs

Each skill can declare the personas it is for in an `assigned_roles` header field (e.g. `assigned_roles: qa, dev`); a skill without it is shared by every persona. A QA session never sees dev-only skills. This is the cheapest filter we have and needs no model involvement. The exact convention is in the [implementation plan](specs/stos-5-skills-plan.md#2-skill-format).

### 4. Keep each skill short and specific

- A skill describes *how to do one job*. It should be a page, not a manual.
- Reference material that is large or only sometimes needed (full ticket templates, long checklists) is a candidate for on-demand loading rather than being inlined (see 5).
- The validator enforces naming, structure, and a hard size limit: at most **1,000 words** per skill body (words = whitespace-separated, header excluded). The limit can be changed with the `SKILLS_MAX_WORDS_SIZE` environment variable; if it is unset or not a positive integer, 1,000 is used. Words are a rough proxy for tokens (about 1.3 tokens per English word), good enough for a budget and checkable offline.

### 5. Progressive disclosure: when to stop inlining

There are two loading strategies:

| Strategy | How it works | When to use |
|---|---|---|
| **Inline** (iteration 1) | Full body of every role-matching skill goes into `system`. | Few skills, each short. Simple, deterministic, cached once. |
| **Index + load on demand** (later) | `system` lists each skill's name and one-line description; the model calls a read-only `load_skill(name)` tool to pull the body into the conversation when the task needs it. | Many skills, or skills with large reference material. |

Inline is the right start: we have one or two skills, and a cached inline prefix costs little per turn. We switch to index + on-demand when the role's skills exceed roughly 5,000 tokens in total or when a skill carries reference material that most sessions do not use. The `description` field in each skill's header is required from day one so this switch needs no content changes.

### 6. Keep the conversation tail lean

These are not part of STOS-5 but are the next biggest levers, noted here so the skills design does not block them:

- **Tool results** are the largest source of growth (a single Jira issue can be thousands of tokens). Options later: ask MCP tools for fewer fields, or use server-side context editing to clear old tool results.
- **Long sessions** can use server-side compaction once conversations approach the context limit.
- **The file system is the memory.** Anything that must survive a session (templates, decisions) lives in the repo and is loaded when needed, not carried in the conversation.

## How we will measure

- `response.usage.cache_read_input_tokens` should be non-zero from the second model call of a session onwards. If it is zero, something above the breakpoint is changing (see rule 2).
- A unit test renders the system blocks twice and asserts they are byte-identical, and that the breakpoint is on the last skills block.
- Skill sizes are checked by the validator against the budget in section 4.

## Decisions (2026-12-01)

1. **Changed.** Skills go in `system`, rendered sorted, with one explicit breakpoint after them, and are **re-loaded every time a persona is chosen or changed** (refresh mechanism). Built as part of agent creation, since STOS-6 creates a fresh agent per persona.
2. **Approved, then moved forward.** Iteration 1 inlined skill bodies; on 2026-12-01 we switched to the index + `load_skill` / `load_template` tools straight away (see [skill-and-template-tools.md](specs/skill-and-template-tools.md)). The system prompt now carries names and descriptions only.
3. **Changed.** The skill header has `description` (required), `assigned_roles` (optional; missing or empty means every persona) and `assigned_tools` (optional; scripts from the skill's own `tools/` folder, in the listed order, checked for availability on load, with a warning to the user if any is unavailable). *Later changed to the Agent Skills format: `SKILL.md` with `name` + `description`, harness fields under `metadata`, and `tools/` renamed `scripts/` (`assigned_scripts`); see the README.*
4. **Approved.** Automatic caching for the conversation tail is part of this work.

## Resolved questions

- Sorting MCP tool definitions: not part of this PR.
- Size budget: hard limit of 1,000 words per skill, overridable with `SKILLS_MAX_WORDS_SIZE`.
