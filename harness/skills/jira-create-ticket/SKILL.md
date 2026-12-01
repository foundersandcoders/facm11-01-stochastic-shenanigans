---
name: jira-create-ticket
description: Create a new Jira ticket from a name, a description and a ticket type (feature, bug, task or chore) given by the user. Use when the user asks to create, open, raise, log or file a ticket, issue or bug in Jira.
metadata:
  template: tickets
---
Use this when the user asks you to create (open, raise, log, file) a new Jira ticket.

## 1. Collect the basics

You need four things. Take what the user already said; ask for anything missing in **one** message, not one question at a time:

- **Name**: a short title for the ticket.
- **Description**: what the ticket is about, in the user's words.
- **Type**: feature, bug, task or chore. "Feature" means a story. If the user is unsure, suggest the type that fits the description and ask them to confirm.
- **Project**: the Jira project key, e.g. `STOS`. If you do not know it, search the user's Jira projects and ask which one.

Do not invent details the user did not give. If something is unclear, ask.

## 2. Draft the ticket

Load the template for the type with `load_template`: `tickets/story` for a feature, `tickets/bug`, `tickets/task` or `tickets/chore`. Follow its structure:

- Put the name in the title line, after the `[Type]` prefix.
- Fill the author sections (for example Summary, User Story, Description, Steps to Reproduce) only with what the user told you. Leave a section's placeholder in place if you have nothing for it, and list it as missing.
- Keep the agent sections (Acceptance Criteria, Edge Cases & Risks, Testing Strategy, Related Tickets, Open Questions) and their `qa-agent` markers as they are in the template, empty. They are filled later, during refinement.

## 3. Confirm, then create

Show the user the draft: project, type, title and description. Ask them to confirm or change it. Only when they confirm, create the issue with the Jira tool, using the matching Jira issue type (Story, Bug, Task; use Task for a chore unless the project has a Chore type).

Then reply with the new ticket key and link, and a one-line list of the sections that are still missing.
