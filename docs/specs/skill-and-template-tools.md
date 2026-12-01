# Skill and template tools: `load_skill` and `load_template`

| | |
|---|---|
| **Ticket** | STOS-5 (same PR, #13) |
| **Builds on** | STOS-5 skills layer ([plan](stos-5-skills-plan.md)), STOS-6 personas, [context engineering](../context-engineering.md) section 5 |
| **Status** | Implemented 2026-12-01 in PR #13 (one change from the draft: see "How the tools reach the agent") |

## Goal

Today every skill for the persona is pasted in full into the system prompt, whether the conversation needs it or not. This change makes skills **on demand**:

1. The system prompt carries only an **index**: each skill's name and one-line description.
2. The agent reads the index, decides whether a skill fits the task, and calls **`load_skill`** to get the full instructions.
3. A skill can name **one template** folder under `docs/templates/`. The agent calls **`load_template`** to read a template only when it needs it.

The agent pays for a skill or template only in conversations that use it, and the always-present prompt stays small and stable. Skills and templates can then grow without making every session more expensive.

```
system prompt (fixed per agent, cached)
  persona prompt + shared rules
  skills index:  - jira-ticket: Create or refine Jira tickets ...
                 - prepare-test-strategy: ...
tools (fixed per agent, cached)
  load_skill(name)        name in {jira-ticket, prepare-test-strategy}
  load_template(name)     name in {tickets/bug, tickets/chore, tickets/story, tickets/task}
  jira__* ...
conversation
  user: refine STOS-12
  assistant -> load_skill("jira-ticket")        <- instructions arrive as a tool result
  assistant -> load_template("tickets/story")   <- only the template it needs
```

## New skill header field: `template`

```
---
name: jira-create-ticket
description: Create a new Jira ticket ... Use when the user asks to create a ticket in Jira.
metadata:
  assigned_roles: qa
  assigned_scripts: check_markers
  template: tickets
---
```

> **Format update (2026-12-01).** Skills now follow the [Agent Skills spec](https://agentskills.io/specification): the file is `SKILL.md` with a required `name` equal to the folder name, scripts live in `scripts/` (field `assigned_scripts`, was `tools/` and `assigned_tools`), and the harness fields (`assigned_roles`, `assigned_scripts`, `template`) sit under the spec's `metadata` map. The `template` rules below are unchanged.

| `template` | Meaning |
|---|---|
| missing, or empty | the skill uses no template |
| one name, e.g. `tickets` | the skill uses the templates in `docs/templates/tickets/` |
| more than one (e.g. `tickets, docs`) | **invalid**: a skill names at most one template folder (single choice) |

**What the name refers to.** The value names a **sub-folder of `docs/templates/`**, e.g. `tickets`. Inside it, each folder that holds a `template.md` is one template the agent can load, named `<folder>/<variant>`:

```
docs/templates/
  tickets/              <- template: tickets
    bug/template.md     <- load_template("tickets/bug")
    chore/template.md   <- load_template("tickets/chore")
    story/template.md   <- load_template("tickets/story")
    task/template.md    <- load_template("tickets/task")
```

A folder can also hold a single `template.md` directly (e.g. `docs/templates/release-notes/template.md`); its template name is then just the folder name (`release-notes`). Single choice means one template *folder* per skill. A folder like `tickets` can still offer several variants, because which ticket type applies is only known once the agent reads the ticket.

**Validation** (added to `convention.py`, so the loader and `python -m harness.skills.validate` agree):

- The value is a single name with no comma, following the naming rule (lowercase words joined by hyphens, at most 50 characters).
- `docs/templates/<name>/` exists and contains at least one `template.md`, either directly or one level down.
- In the validator a missing folder is an **error**. At load time it is a **warning**: the skill still loads without a template, as with unavailable tools (`[skills] jira-ticket: template 'tickets' is not available (docs/templates/tickets/ not found); the skill will run without it`).

## Tool 1: `load_skill`

**Definition** (built when the agent is created, from the persona's skills):

```json
{
  "name": "load_skill",
  "description": "Load the full instructions of one of the skills listed in the system prompt. Call it before starting a task that matches a skill's description, then follow the instructions it returns. Skip it when no skill fits the task.",
  "input_schema": {
    "type": "object",
    "properties": {
      "name": {"type": "string", "enum": ["jira-ticket"], "description": "Skill name from the skills list"}
    },
    "required": ["name"],
    "additionalProperties": false
  },
  "strict": true
}
```

The `enum` holds exactly the persona's skill names, sorted, so the model cannot ask for a skill outside its persona and the definition is the same on every request.

**Result** (a text tool result):

```
<skill name="jira-ticket">
<body of jira-ticket.md>
</skill>
Template: tickets. Load one with load_template: tickets/bug, tickets/chore, tickets/story, tickets/task.
```

The `Template:` line appears only when the skill has an available template. It tells the agent which `load_template` names belong to this skill.

**Errors** (returned as `is_error: true`, never raised):

- An unknown name (only possible if the schema is bypassed) gets: `unknown skill 'x'; available: jira-ticket`.

**Repeat calls.** A second `load_skill` for the same skill in the same conversation returns the skill's **description** and a short note, not the body:

```
Skill 'jira-ticket' is already loaded earlier in this conversation; follow those instructions.
Description: Create or refine Jira tickets so they follow the team's ticket templates
```

Every repeat call therefore costs a line or two, never the full body again, and a long session does not fill up with copies.

## Tool 2: `load_template`

**Definition:**

```json
{
  "name": "load_template",
  "description": "Load a document template named by a skill you have loaded. Returns the template as markdown; follow its structure and markers.",
  "input_schema": {
    "type": "object",
    "properties": {
      "name": {"type": "string", "enum": ["tickets/bug", "tickets/chore", "tickets/story", "tickets/task"], "description": "Template name, e.g. tickets/story"}
    },
    "required": ["name"],
    "additionalProperties": false
  },
  "strict": true
}
```

The `enum` holds the templates of the persona's skills only (the union of their `template` folders), sorted. No other file under `docs/` can be read through this tool, and because names come from the enum and not from a free path, there is no path traversal to guard against.

**Result:** the raw contents of `docs/templates/<name>/template.md`.

**Errors:** an unknown name gets `unknown template 'x'; available: tickets/bug, ...`. A file that has been deleted since the agent started gets `template 'tickets/story' is no longer available`.

**Repeat calls** return the template again. Templates are short and may be needed again after edits, so the saving is not worth the extra state.

**Is a loaded skill required first?** No. The enum already limits templates to the persona's skills, and requiring an order would add state for little benefit. The tool description steers the agent towards loading the skill first.

## The skills index in the system prompt

Appended after the persona prompt and shared rules (STOS-6), with the cache breakpoint on it:

```
## Skills

Skills are instructions for specific tasks. Before starting a task that matches a
skill below, call load_skill with its name and follow what it returns. If no skill
fits, carry on without one.

- jira-ticket: Create or refine Jira tickets so they follow the team's ticket templates
```

- Built once when the agent is created. With STOS-6, `/use <persona>` creates a fresh agent, so the index, the tool enums and the history all start fresh together (this is how `new_agent()` already builds the inline skills today).
- Sorted by skill name. Same persona and same files give the same bytes, so the prefix stays cached.
- A persona with no skills gets no index and neither tool. The request is then exactly what STOS-6 sends today.

## How the tools reach the agent

The agent takes one tool provider (`definitions()` and `call()`). This adds:

- `SkillTools(skills, templates_dir)` in `harness/skills/tools.py`: definitions for `load_skill` and `load_template`, and a `call()` that answers from what was loaded when the agent was created.
- `CombinedTools(*providers)` in `harness/tools.py`: definitions from each provider in order (skill tools first, then MCP), and `call()` routes by tool name.

The skill tools are **read-only and local**. As built, they go *through* the approval gate rather than around it: `SkillTools.is_read_only()` says yes for both, so `GatedTools` runs them without asking, and `--deny`, `--allow` and the `--json` tool-call history apply to them exactly as to MCP tools. (The draft said "bypass the gate"; going through it reuses all of that for free.) The gate is therefore built per agent, in `new_agent()`, around `CombinedTools(SkillTools(skills), toolbox)`. `--deny 'load_*'` turns on-demand loading off. Tool definitions are fixed for the agent's lifetime, which keeps the cached prefix stable.

**What is read when:** skill bodies are read from disk when the agent is created; that is when the validator checks run and missing tools or templates produce warnings. Template files are read on each `load_template` call. Editing a skill takes effect at the next `/use` or restart.

## What changes from STOS-5

| STOS-5 (PR #13) | This change |
|---|---|
| Full skill bodies in the system prompt | Index only (name and description); bodies via `load_skill` |
| `SkillSession` refresh keeps history on persona change | Already removed when merging STOS-6: `/use` builds a fresh agent |
| Skill header: `description`, `assigned_roles`, `assigned_tools` | Adds `template` (optional, single folder) |
| No skills in the repo (`jira-ticket` was removed) | Unchanged; `jira-ticket` appears in this doc only as an example |
| Word limit covers the skill body | Unchanged. Templates are not counted: they are loaded only when needed. |

`assigned_scripts` (formerly `assigned_tools`) are still checked but not run. Running them stays a later iteration.

## Tests (offline)

| File | Covers |
|---|---|
| `tests/test_skill_validate.py` | `template`: missing and empty valid; `tickets` valid when the folder has templates; `tickets, docs` rejected (single choice); bad name rejected; missing folder is an error; a folder with no `template.md` is an error. |
| `tests/test_skill_tools.py` | Definitions: enums are the persona's skills and templates, sorted, `strict` on; no skills gives no definitions. `load_skill`: returns body and `Template:` line; repeat call returns the note and the description, not the body; unknown name is an error. `load_template`: returns the file contents; unknown name and deleted file are errors; a template outside the persona's skills is not in the enum. |
| `tests/test_skills.py` | Index rendering: sorted, byte-identical across calls, breakpoint on the last block, absent with no skills. Missing template warns and the skill loads without it. |
| `tests/test_tools.py` | `CombinedTools`: definitions in provider order, calls routed by name, unknown tool is an error. |
| `tests/test_cli.py` | `new_agent("qa", ...)` gives the index in `system` and both tools; `/use dev` rebuilds them for dev; `--deny 'load_*'` hides both. |

## Decisions (2026-12-01)

1. **Template variants:** a template folder may hold several sub-folders, each with a `template.md`, loaded as `<folder>/<variant>` (e.g. `tickets/story`). This was preferred as easier to understand. A skill still names exactly one folder.
2. **Repeat `load_skill` calls** return the skill's description and an "already loaded" note, not the body, so a repeat is always short. If old turns are ever trimmed later (context editing or compaction), this needs revisiting, because the body would no longer be in the conversation.
3. **Ticket:** part of STOS-5, delivered in the existing PR #13 on `feature/STOS-5`.
