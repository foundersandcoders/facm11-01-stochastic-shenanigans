# Ticket Templates

Templates defining the structure of issue-tracker tickets (Jira, Linear, ...). They are the source of truth for what a ticket of each type must contain, and are used by humans when writing tickets and by the [QA Refinement Agent](../specs/agent-harness-qa-refinement.md) when refining and writing them back.

## Layout

```
docs/templates/
  tickets/              # issue-tracker tickets
    bug/template.md
    story/template.md
    task/template.md
    chore/template.md
```

Ticket templates live under `tickets/` so it is clear they refer to the issue tracker. One folder per ticket type. Add a new type by adding a folder under `tickets/` with a `template.md`. Tracker-specific mappings (e.g. Jira issue type or custom field names) belong in the same folder if needed, never in the template body.

## Ownership model

Every template has two kinds of section:

| Kind | Written by | Agent may edit? |
|---|---|---|
| **Author sections** (Summary, Description, Context, ...) | Ticket author | **No.** Never modified or deleted by the agent. |
| **Agent sections** (Acceptance Criteria, Edge Cases & Risks, Testing Strategy, Related Tickets, Open Questions) | QA Refinement Agent, after human approval | Yes, only between its markers. |

## Markers

Agent sections are wrapped in markers so re-runs update them in place instead of duplicating:

```
<!-- qa-agent:begin <section-id> -->
...content...
<!-- qa-agent:end <section-id> -->
```

Section ids: `acceptance-criteria`, `edge-cases`, `testing-strategy`, `related-tickets`, `open-questions`.

Rules:
- Content outside markers is never touched.
- If a tracker strips HTML comments, the adapter must use an equivalent invisible delimiter (e.g. a Jira panel or a fixed heading) and the read-after-write check must confirm it survived.
- Placeholders in `<angle brackets>` are replaced; guidance in `_italics_` is removed once filled.

## Stable IDs

Acceptance criteria, edge cases and open questions are numbered so tests, reviews and evals can refer to them:

| Section | ID | Example |
|---|---|---|
| Acceptance Criteria | AC-n | `- **AC-1** Given ... when ... then ...` |
| Edge Cases & Risks | EC-n | `- **EC-1** Basket of exactly £150.00 (source: codebase)` |
| Open Questions | Q-n | `- **Q-1** Is £150.00 "more than £150"?` |

Rules:
- Numbers start at 1 in each section and are never reused or renumbered, across versions and re-runs. A new item takes the next free number.
- A dropped item keeps its line, struck through with the reason: `- ~~**AC-3**~~ removed in version 2: covered by AC-1`.
- Testing Strategy, test titles and test comments refer to items by ID (`AC-2`, `EC-4`), so the AC-to-test mapping stays visible.

## Which sections apply per type

| Section | bug | story | task | chore |
|---|:-:|:-:|:-:|:-:|
| Acceptance Criteria | yes | yes | yes | yes (light) |
| Edge Cases & Risks | yes | yes | optional | optional |
| Testing Strategy | yes | yes | yes | optional |
| Related Tickets | yes | yes | yes | yes |
| Open Questions | yes | yes | yes | yes |

"Optional" means the agent includes the section only when it finds something worth saying, rather than writing filler.

## Definition of Ready

A ticket is ready for development when all author sections are filled, all applicable agent sections are approved and written back, and Open Questions is empty or each item has an answer.
