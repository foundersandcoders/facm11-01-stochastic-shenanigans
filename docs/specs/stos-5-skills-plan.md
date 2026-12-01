# STOS-5 implementation plan: Skills and Templates

| | |
|---|---|
| **Ticket** | STOS-5, "Add Skills and Templates support in the agentic harness" |
| **Status** | Approved 2026-12-01; implemented on `feature/STOS-5` |
| **Depends on** | [Context engineering](../context-engineering.md) (approved); STOS-6 personas (merged in PR #12) |
| **Next** | [Skill and template tools](skill-and-template-tools.md): on-demand `load_skill` / `load_template` |

> **Update after merging STOS-6 (2026-12-01).** Persona selection landed in PR #12 while this was in review. STOS-6 creates a **fresh agent** for each persona (start-up and `/use`), so the planned `SkillSession` refresh and `Agent.set_system()` were dropped: building the agent is the refresh. Sections 5 and 6 below and the tests table describe what was built after the merge.

## Approach

Start simple and stay decoupled. The skills layer takes the persona as a plain argument and returns what goes into the system prompt. It does not know how the persona is chosen; the CLI (STOS-6) calls it whenever it creates an agent.

```
persona chosen at start-up or with /use (STOS-6)
   --> new_agent(persona)
         skills.load(persona)            re-reads harness/skills/ from disk, warns about missing tools
         build_system(persona, skills)   persona prompt + shared rules, then skills; breakpoint on the last block
         Agent(tools, system=blocks)     fresh history
```

## Phase 0: research (ticket steps 5-6)

- [`docs/context-engineering.md`](../context-engineering.md): approved 2026-12-01 with changes. Decisions are recorded at the end of that doc.

## Phase 1: implementation

### 1. Move the ticket templates

- `git mv docs/templates/{bug,chore,story,task} docs/templates/tickets/` (history kept).
- Update the layout block in `docs/templates/README.md`. The spec links point at the README, which stays put, so no other file changes.

### 2. Skill format

```
harness/skills/
  __init__.py                 # loader and rendering
  convention.py               # parsing and checks shared by loader and validator
  validate.py                 # validator CLI
  jira-ticket/
    jira-ticket.md            # required, same name as the folder
    tools/                    # optional, Python scripts only
      check_markers.py
```

`<name>.md` starts with a header block:

```
---
description: One line on what the skill does and when to use it
assigned_roles: qa, dev
assigned_tools: fetch_ticket, check_markers
---
<instructions, at most 1,000 words>
```

| Field | Required | Meaning |
|---|---|---|
| `description` | yes | One line. Used later for the skills index (on-demand loading). |
| `assigned_roles` | no | Personas that get the skill. Missing or empty: every persona. |
| `assigned_tools` | no | Scripts from this skill's `tools/` folder, in the order they are listed. Missing or empty: no tools. |

**List format** (both list fields): items separated by a comma **and one space** (`qa, dev`). `qa,dev`, `qa ,dev` and empty items (`qa, , dev`) are invalid, so the convention stays uniform.

**`assigned_roles` matching:** exact and case-sensitive. A skill loads when any of its roles equals the configured persona. No prefixes, wildcards or aliases. Role names follow the skill naming rule.

| `assigned_roles` | Loaded for |
|---|---|
| missing, or empty (`assigned_roles:`) | every persona |
| `qa` | the `qa` persona only |
| `qa, dev` | `qa` and `dev` |

**`assigned_tools`:** each item is a script name without `.py` (`check_markers` means `tools/check_markers.py`). Names must be valid Python module names (`^[a-z][a-z0-9_]*$`). Scripts are read in the listed order. A tool is **available** when its file exists and compiles as Python (checked with `compile()`, never executed). Scripts in `tools/` that are not listed are ignored.

**Naming rule** (skills and roles): lowercase letters and digits, words joined by single hyphens, 1-50 characters (`^[a-z0-9]+(-[a-z0-9]+)*$`). Examples: `jira-ticket`, `prepare-test-strategy`.

**Size limit:** the body (header excluded) has at most `SKILLS_MAX_WORDS_SIZE` words, counted as whitespace-separated words. The env var is read if set; if it is unset or not a positive integer, the limit is 1,000 (an invalid value also logs a warning). Added to `.env.example`.

The header parser is ~15 lines of plain Python (`key: value` lines between `---` markers), so no new dependency.

### 3. Validator: `harness/skills/validate.py`

Run as `python -m harness.skills.validate [path]` (default: `harness/skills`). It checks every skill folder for:

- a folder name that follows the naming rule
- `<name>.md` exists, matches the folder name, and has a non-empty body
- a non-empty `description`
- `assigned_roles` and `assigned_tools`, if non-empty, use the list format; role names follow the naming rule; tool names are valid module names
- every `assigned_tools` entry is available (exists and compiles)
- the body is within the word limit

It prints one line per problem (`<skill>: <problem>`) and exits 1 if there are any, 0 otherwise. Missing tools are an **error** here, so CI catches them before anyone runs the harness.

The loader reuses the same check functions, so the CLI and the harness can never disagree.

### 4. Loader: `harness/skills/__init__.py`

```python
@dataclass(frozen=True)
class Skill:
    name: str
    description: str
    assigned_roles: tuple[str, ...]   # empty = every persona
    tools: tuple[Path, ...]           # available tools, in assigned order
    missing_tools: tuple[tuple[str, str], ...]  # (name, reason) assigned but unavailable
    body: str
    path: Path

    def is_for(self, persona) -> bool:
        return not self.assigned_roles or persona in self.assigned_roles

def load(persona, root=SKILLS_DIR) -> list[Skill]   # re-reads disk; valid skills for persona, sorted by name
def render_system(skills) -> list[dict] | None        # system blocks, cache_control on the last
```

- Folders are discovered the same way `harness/mcp` discovers integrations: every sub-folder is a module, nothing to register.
- `load()` always re-reads from disk, which is what makes a refresh pick up edits.
- **Invalid skills** (bad name, header, format, over the word limit) are skipped with a logged warning, like an unconfigured MCP integration. The harness never crashes on a bad skill.
- **Unavailable tools** do not skip the skill: it still loads, with the tool listed in `missing_tools`. The user sees a warning when that persona's skills load, e.g. `[skills] jira-ticket: tool 'check_markers' is not available (tools/check_markers.py not found); the skill will run without it`.
- `persona=None` returns only skills with no `assigned_roles` (open to every persona).
- Rendering follows the context-engineering rules: sorted, stable bytes, one breakpoint after the last skill.

### 5. Refresh mechanism (as built, on STOS-6)

```python
def new_agent(persona, tools):              # harness/__main__.py
    skills = load_skills(persona, SKILLS_DIR)        # re-read from disk every time
    return Agent(tools=tools, system=build_system(persona, skills))
```

- Called at start-up and on every `/use <persona>`. Each call re-reads the skills, so edits on disk are picked up at the next persona switch or restart.
- STOS-6 gives every persona switch a fresh conversation, so there is no history to keep and no `set_system()`.
- `load()` warns the user (stderr) about unavailable tools of the skills it returns. The CLI prints `[skills] loaded: [...]`.

### 6. Agent changes (small)

- `Agent(tools=None, system=None)` (`system` arrived with STOS-6); `system` may be a string or a list of blocks, and is fixed for the agent's lifetime.
- Top-level automatic caching (`cache_control={"type": "ephemeral"}`) on every request for the conversation tail (decision 4).

### 7. First skill: `jira-ticket` (`assigned_roles: qa`)

Tells the agent to follow the ticket templates when it creates or refines tickets: pick the template by issue type, keep author sections untouched, write only between `qa-agent` markers. No `assigned_tools` in the first version. How it gets the template text is the remaining open question.

### 8. Not in this iteration

- Tool scripts are checked for availability but **not executed**, and not exposed to the model. Running them, and hooks in the style of Claude Code hooks, come in a later iteration. (The interface those scripts must provide is defined then.)
- Index + on-demand loading (`load_skill` and `load_template` tools): designed in [skill-and-template-tools.md](skill-and-template-tools.md).
- Sorting MCP tool definitions: separate follow-up.

### 9. Docs

- README: a "Skills" section covering how to add a skill, the header fields, the naming rule, the word limit and `SKILLS_MAX_WORDS_SIZE`, and how to run the validator.
- `.env.example`: `# SKILLS_MAX_WORDS_SIZE=1000`.

## Unit tests (offline, `uv run pytest`)

| File | Covers |
|---|---|
| `tests/test_skill_validate.py` | **Names**: valid, uppercase, underscore, double/leading/trailing hyphen, 50 vs 51 chars. **Files**: missing, mismatched, empty `.md`. **Header**: missing `description`. **`assigned_roles`**: missing and empty valid; `qa`, `qa, dev` valid; `qa,dev`, `qa ,dev`, `qa, , dev`, `QA` rejected. **`assigned_tools`**: listed tool present and valid passes; missing file, syntax error, bad name (`Check-Markers`) fail; unlisted scripts ignored. **Word limit**: 1,000 words pass, 1,001 fail; `SKILLS_MAX_WORDS_SIZE=5` applies; `abc`, `0`, `-1` fall back to 1,000 with a warning. **CLI**: exit codes 0/1. **The repo's real `harness/skills/` passes**, so a broken skill fails CI. |
| `tests/test_skills.py` | Loads skills from a temp folder, ignores stray files, sorted order. **Persona matching**: no `assigned_roles` loads for any persona and for `None`; `qa, dev` loads for `qa` and `dev`, not `ops`, `Qa` or `None`. **Tools**: kept in assigned order; an unavailable tool keeps the skill loaded, fills `missing_tools`, and logs the warning. Invalid skill skipped with a warning. **Rendering**: byte-identical across calls, `cache_control` only on the last block. |
| `tests/test_cli.py` | The persona's skills follow the persona prompt; one cache breakpoint, on the last block; `/use` re-reads skills from disk for the new persona; a persona with no skills gets only its prompt; the repo's `jira-ticket` loads for `qa` and not `dev`. |
| `tests/test_agent.py` | `system` sent when set (string or blocks) and absent when `None`; top-level `cache_control` present on every request. |
| `tests/test_templates.py` | Every type listed in `docs/templates/README.md` exists under `docs/templates/tickets/<type>/template.md`. |

## Delivery

One branch, `feature/STOS-5` (so the Jira/GitHub integration links it), and one PR containing the research doc, this plan and the implementation, in small commits: docs; templates move; skills layer + tests; agent `system`/caching + tests; CLI wiring and `jira-ticket` skill; README and `.env.example`.

## Open questions

1. **Commit author.** Vladimir (ticket assignee) or Zak?

## Resolved

- **How `jira-ticket` gets the template text (2026-12-01): option (c).** The skill body names the template paths (`docs/templates/tickets/<type>/template.md`) and summarises the rules (author vs agent sections, `qa-agent` markers, which sections apply per type, approval before write-back) within the 1,000-word limit. Trade-off accepted: the agent gets the rules, not each template's exact headings, and the summary is kept in sync by hand. Later, a tool script in `jira-ticket/tools/` that returns one template by type replaces the summary once tool execution exists. Rejected for now: pasting the full templates into the skill (breaks the word limit, loads all four every time).
