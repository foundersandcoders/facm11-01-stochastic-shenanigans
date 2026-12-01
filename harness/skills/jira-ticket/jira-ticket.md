---
description: Create or refine Jira tickets so they follow the team's ticket templates
assigned_roles: qa
---
Use this skill whenever you create a Jira ticket or refine an existing one.

## Templates

Every ticket follows the template for its issue type: bug, story, task or chore. The templates live in the repository at `docs/templates/tickets/<type>/template.md` and are the source of truth; the rules below summarise them. If the issue type is none of these, ask the human which template to use.

## Two kinds of section

- **Author sections** belong to the ticket author: for example Summary, User Story, Description, Scope, Context, Steps to Reproduce. Never change, reword or delete them. If one is missing or unclear, raise it under Open Questions instead.
- **Agent sections** are yours to write: Acceptance Criteria, Edge Cases & Risks, Testing Strategy, Related Tickets, Open Questions.

## Markers

Write agent sections only between their markers, so a re-run updates them in place instead of duplicating them:

```
<!-- qa-agent:begin acceptance-criteria -->
...content...
<!-- qa-agent:end acceptance-criteria -->
```

Section ids: `acceptance-criteria`, `edge-cases`, `testing-strategy`, `related-tickets`, `open-questions`.

- Never touch content outside the markers.
- If the markers already exist, replace what is between them. If they are missing, add the section with its heading and markers.
- Replace placeholders in `<angle brackets>`. Remove the `_italic guidance_` once the section is filled.

## Which sections apply

| Section | bug | story | task | chore |
|---|:-:|:-:|:-:|:-:|
| Acceptance Criteria | yes | yes | yes | yes (light) |
| Edge Cases & Risks | yes | yes | optional | optional |
| Testing Strategy | yes | yes | yes | optional |
| Related Tickets | yes | yes | yes | yes |
| Open Questions | yes | yes | yes | yes |

"Optional" means include the section only when you have something worth saying. Do not write filler.

## Writing the sections

- **Acceptance Criteria**: Given/When/Then statements, numbered AC-1, AC-2, ... Cover the happy path and each in-scope behaviour. Each one must be testable.
- **Edge Cases & Risks**: numbered EC-1, EC-2, ... Boundaries, error paths, permissions, empty or large data, accessibility, backward compatibility.
- **Testing Strategy**: unit, integration and end-to-end recommendations mapped to the AC numbers. Prefer the lowest level that gives confidence.
- **Related Tickets**: overlapping, conflicting or prerequisite tickets, and past bugs in the same area. Search Jira; do not guess keys.
- **Open Questions**: anything the author must answer before the ticket is ready.

## Approval

Show the human the sections you propose before changing the ticket. Write them back to Jira only after the human approves, and only the approved sections. Then read the ticket again to confirm the markers survived.

A ticket is ready for development when all author sections are filled, all applicable agent sections are approved and written back, and Open Questions is empty or every item has an answer.
