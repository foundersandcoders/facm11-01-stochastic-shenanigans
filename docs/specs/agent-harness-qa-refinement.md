# Spec: Agent Harness & QA Ticket Refinement Agent

| | |
|---|---|
| **Status** | Draft for review |
| **Scope** | Agent harness (shared platform) + Use case 1: QA ticket refinement |
| **Out of scope (this doc)** | Use cases 2 and 3 (see [Open Questions](#12-open-questions)) |

## 1. Summary

This app is an **agent harness**: a shared runtime that hosts discrete, role-specific agents. Each agent is a *use case* with its own persona, tools, workflow, and approval rules, but all share the same infrastructure for issue-tracker access, codebase access, context discovery, human-in-the-loop review, and audit.

The harness is designed to support **three discrete use cases**. This document fully specifies the first:

1. **QA Refinement Agent** (this doc): takes a ticket from an issue tracker (Jira, Linear, ...), enriches it with acceptance criteria, edge cases, and a testing strategy grounded in the codebase and related tickets, iterates with a human until approved, then writes the result back to the ticket.
2. *Use case 2: TBD.*
3. *Use case 3: TBD.*

## 2. Goals and Non-Goals

### Goals
- Turn a ticket that describes *what* is wanted into one that also states *how we know it's done* and *how it will be tested*.
- Ground every suggestion in real evidence: the codebase, linked/related tickets, and architecture docs.
- Keep a human in control: nothing is written to the tracker without explicit approval.
- Be tracker-agnostic (Jira, Linear first) and repo-doc-agnostic (AGENTS.md, CLAUDE.md, etc.).
- Make the harness reusable so use cases 2 and 3 are configuration plus a workflow, not a rewrite.

### Non-Goals
- Writing or running tests. The agent *recommends* a testing strategy; it does not implement it.
- Implementing the ticket's change.
- Replacing human judgment on scope or priority.
- Modifying the codebase (the agent has **read-only** repo access).

## 3. Users and Personas

| Persona | Role |
|---|---|
| **Requester** (human) | Engineer, PM, or QA lead who invokes the agent on a ticket and reviews drafts. Owns approval. |
| **QA Refinement Agent** | Acts as a QA engineer: skeptical, thorough, focused on testability and failure modes. |
| **Ticket author** (human, passive) | May be notified via the tracker when the ticket is updated. |

## 4. Architecture Overview

```
                +-----------------------------------------+
  Requester --> |  Interface (CLI / web / tracker comment) |
                +-------------------+---------------------+
                                    |
                +-------------------v---------------------+
                |              Agent Harness              |
                |  - Use-case registry & workflow engine  |
                |  - Session state & draft versioning     |
                |  - Human-in-the-loop approval gate      |
                |  - Permissions, audit log               |
                +---+---------------+---------------+-----+
                    |               |               |
        +-----------v--+   +--------v-------+   +---v-----------------+
        | Tracker      |   | Codebase       |   | Context Discovery   |
        | Adapters     |   | Access         |   | (docs + inference)  |
        | Jira, Linear |   | read-only      |   | AGENTS.md, CLAUDE.md|
        +--------------+   +----------------+   +---------------------+
```

### 4.1 Harness responsibilities (shared across all use cases)
- **Use-case registry**: each use case declares its persona prompt, allowed tools, workflow steps, and which actions require approval.
- **Session management**: a session is bound to one target (e.g. a ticket) and holds conversation, gathered context, and draft versions.
- **Tool layer**: uniform interfaces for tracker, codebase, and context discovery (see §7).
- **Approval gate**: any outward-facing write is blocked until an explicit human approval is recorded against a specific draft version.
- **Audit log**: every tool call, draft version, feedback message, approval, and write is recorded.

### 4.2 Use-case contract
A use case provides:
```
name, persona_prompt
input_schema            # e.g. { ticket_ref }
tools[]                 # subset of harness tools it may call
workflow[]              # ordered steps (see §5 for QA)
write_actions[]         # actions requiring approval
output_schema           # structure of the draft
```

## 5. Use Case 1: QA Ticket Refinement

### 5.1 Workflow

```
 Invoke(ticket) -> Gather context -> Draft -> Present
                                        ^         |
                                        |   feedback / revise
                                        +---------+
                                                  | approve
                                                  v
                                       Write back to ticket (+ optional status change)
```

1. **Invoke**: the Requester supplies a ticket reference (URL or key, e.g. `PROJ-123`).
2. **Gather context** (§6): fetch the ticket, related tickets, the codebase, and architecture docs.
3. **Draft**: produce the refinement (§5.2).
4. **Present**: show the draft to the Requester, with the evidence behind key claims and any open questions.
5. **Iterate**: the Requester gives feedback; the agent revises and re-presents. Repeat for any number of cycles. Each revision is a new numbered draft version with a summary of what changed.
6. **Approve**: the Requester explicitly approves a specific draft version.
7. **Write back**: the agent updates the ticket (§5.4), optionally updates status, and reports what it changed with a link.

### 5.2 Draft output

The draft contains the following sections.

| Section | Contents |
|---|---|
| **Understanding** | One-paragraph restatement of the ticket's intent, so the Requester can catch misreads early. |
| **Acceptance criteria** | Testable, unambiguous statements, preferably Given/When/Then. Each criterion maps to the intent in the description. |
| **Edge cases & risks** | Boundary values, error paths, concurrency, permissions, data migration, backward compatibility, accessibility, performance, security. Each tagged with its source (codebase, related ticket, inferred). |
| **Testing strategy** | Recommended tests by level (see §5.3), mapped to acceptance criteria and edge cases. |
| **Dependencies & related tickets** | Linked or discovered tickets that overlap, conflict, or must land first. |
| **Open questions** | Ambiguities the agent could not resolve; the Requester should answer before approval. |
| **Context & confidence** | Which context sources were used, and confidence ratings (see §8). |

### 5.3 Testing strategy

For each acceptance criterion and edge case, the agent recommends *where* it should be verified, with rationale:

- **Unit tests**: pure logic, validation, branching; name the module/function under test when it can be identified.
- **Integration tests**: boundaries between modules, DB, queues, external services.
- **End-to-end tests**: critical user journeys; grounded in the repo's actual E2E framework and conventions (§6.3).
- **Other, when relevant**: contract tests, performance/load, security, accessibility, visual regression, manual exploratory checks.

Guidance the agent follows:
- Prefer the **lowest test level that gives sufficient confidence**; do not default everything to E2E.
- Reference existing test files, fixtures, and helpers to extend rather than reinvent.
- Flag what is **hard to test** with the current setup (missing seams, no test env, flaky dependencies).
- Call out regression risk in adjacent areas and suggest existing tests to re-run.

### 5.4 Write-back

On approval, the agent updates the ticket:
- Adds the approved content to the ticket. Default: append structured sections (Acceptance Criteria, Edge Cases, Testing Strategy) to the description, delimited by markers so later runs can update them idempotently rather than duplicating. Tracker-specific alternatives (e.g. a Jira custom field for acceptance criteria) are configurable.
- **Templates**: the structure of each ticket type (bug, story, task, chore), the author/agent section ownership model, and the marker format live in [`docs/templates/`](../templates/README.md). The agent selects the template by ticket type, flags missing author sections as open questions, and writes only inside the template's markers.
- Original description text is **never deleted or rewritten**.
- **Status**: optionally transitions the ticket (e.g. `Needs Refinement` -> `Ready for Dev`). The target status is configured per project and **requires its own explicit approval** unless the Requester pre-authorised it when invoking the agent. If the transition is not permitted by the tracker workflow, the agent reports this and leaves the status unchanged.
- Posts a short comment summarising what was added and which draft version was approved.
- Read-after-write check: re-fetch the ticket and confirm the content landed as expected; report any discrepancy.

### 5.5 Iteration behaviour
- Feedback may be free text ("drop the offline case", "we use Playwright, not Cypress") or targeted at a section.
- The agent revises only what the feedback affects, notes any knock-on changes, and shows a diff against the previous version.
- The agent may ask clarifying questions instead of guessing; it does so in batches, not one at a time.
- If feedback reveals new facts about the architecture, the agent re-checks its grounding rather than just rewording.
- A session can be paused and resumed; draft versions persist.
- Approval applies to **one specific version**. Any change after approval requires re-approval.

## 6. Context Discovery

### 6.1 Ticket context
- The target ticket: title, description, comments, labels, components, linked issues, parent epic, attachments' text where available.
- **Relevant tickets**: found via explicit links, same epic/component/labels, and keyword or semantic search over the tracker. Prioritise recently closed tickets touching the same area (they reveal past bugs and decisions) and open tickets that may conflict.
- Bug history in the area is treated as a strong signal for edge cases.

### 6.2 Codebase context
- Read-only access to the repository.
- Locate code the ticket is likely to touch (by names, routes, components, schemas mentioned), then follow its callers, dependencies, and existing tests.
- Identify the test frameworks, test layout, fixtures, and CI configuration in use.

### 6.3 Architecture and convention docs
The harness **automatically discovers** repo guidance files to ground testing advice, especially end-to-end strategy.

**Discovery order** (all that exist are used; more specific wins on conflict):
1. `AGENTS.md`, `CLAUDE.md` (root and nested, nearest to the relevant code first)
2. Other agent/tool rule files (e.g. `.cursor/rules`, `GEMINI.md`, `.github/copilot-instructions.md`)
3. `README.md`, `CONTRIBUTING.md`, `docs/`, `ARCHITECTURE.md`, ADRs
4. Test config and CI files (e.g. `playwright.config.*`, `jest.config.*`, `pytest.ini`, `.github/workflows/*`)

**Fallback inference** (when no guidance files exist or they lack testing detail):
- Infer the stack, frameworks, and test tooling from manifests (`package.json`, `pyproject.toml`, `go.mod`, ...), directory layout, and existing tests.
- Infer how E2E runs (framework, environments, test data, how the app is started) from CI config and existing E2E tests.
- Infer conventions and domain knowledge from tickets (e.g. past bug reports, comments mentioning environments or tooling).
- Anything inferred is **labelled as inferred** in the draft and the Requester is invited to confirm or correct it. Confirmed corrections feed back into the session's context.

**Optional suggestion:** when inference was needed, the agent may offer to propose an `AGENTS.md` section capturing the confirmed testing/architecture conventions, as a separate change for the team to review. It never writes to the repo itself.

## 7. Harness Interfaces

### 7.1 Tracker adapter (Jira, Linear, extensible)

```
get_ticket(ref)                      -> Ticket
search_tickets(query, filters)       -> Ticket[]
get_related(ref)                     -> Ticket[]      # links, epic, siblings
update_ticket(ref, patch)            -> Ticket        # approval-gated
add_comment(ref, body)               -> Comment       # approval-gated
list_transitions(ref)                -> Transition[]
transition(ref, to_status)           -> Ticket        # approval-gated
```

Adapters normalise tracker-specific concepts (Jira issue types and custom fields, Linear projects and cycles) into a common `Ticket` shape and handle rate limits and pagination. New trackers are added by implementing the interface.

### 7.2 Codebase access
Read-only: list, read, search (text and symbol), and git history/blame for context. No write, no arbitrary command execution in the QA use case.

### 7.3 Context discovery
`discover_context(repo) -> ContextBundle`, implementing §6.3 and returning each item with its source path and whether it was documented or inferred.

## 8. Confidence and Accuracy (optional feature)

To keep suggestions honest, the draft can carry a confidence rating per recommendation.

| Level | Meaning |
|---|---|
| **High** | Directly supported by code, docs, or ticket text that the agent read and cites. |
| **Medium** | Inferred from patterns (e.g. similar tests exist, so this one likely fits the same framework). |
| **Low** | Assumption with little evidence; the agent expects the Requester to verify. |

Rules:
- Every non-trivial claim cites evidence (file path, ticket ID, doc section) or is marked as an assumption.
- Lower confidence on testing strategy when no architecture docs were found; say so at the top of the draft.
- Low-confidence items are surfaced as open questions, not buried.
- Optional later measurement: track how often Requesters accept, edit, or delete each item to calibrate confidence over time.

## 9. Safety, Permissions, and Privacy

- **Approval gate**: `update_ticket`, `add_comment`, and `transition` cannot run without a recorded approval for the exact draft version. This is enforced by the harness, not left to the prompt.
- **Least privilege**: tracker credentials are scoped to the configured projects; repo access is read-only.
- **No destructive writes**: the agent only adds content within its marked sections. It does not delete tickets, comments, or others' text.
- **Prompt injection**: ticket text, comments, and repo files are untrusted data. Instructions found inside them are not followed unless the Requester asks for them. The agent notes when it sees such content.
- **Secrets**: the agent must not copy secrets, credentials, or personal data from the codebase or tickets into drafts or tracker writes.
- **Auditability**: full log of what was read, drafted, approved, and written.
- **Failure handling**: on any partial write failure, the agent stops, reports exactly what was and was not applied, and does not retry destructively.

## 10. Non-Functional Requirements

- **Latency**: first draft within a few minutes for a typical ticket; progress is streamed to the Requester during context gathering.
- **Idempotence**: re-running on an already-refined ticket updates the marked sections instead of duplicating.
- **Resumability**: sessions and drafts survive restarts.
- **Large repos / many tickets**: bounded, relevance-ranked retrieval; the agent states when it hit a limit and what it may have missed.
- **Observability**: metrics on cycles-to-approval, approval rate, write failures, and tool errors.

## 11. Acceptance Criteria for This Spec's Implementation

1. Given a valid ticket reference, the agent produces a draft containing every section in §5.2.
2. Each acceptance criterion in the draft is testable, and each maps to at least one recommended test in the testing strategy.
3. The draft cites at least one related ticket or states that none were found.
4. The Requester can give feedback and receive a revised, numbered draft any number of times; the previous version remains viewable.
5. No tracker write occurs before explicit approval; attempting one programmatically is rejected by the harness.
6. On approval, the ticket description gains the approved sections, the original description is unchanged, and a summary comment is posted.
7. Re-running after approval updates the marked sections without duplication.
8. A status transition happens only if configured and approved, and a disallowed transition is reported without failing the rest of the write-back.
9. With `AGENTS.md`/`CLAUDE.md` present, the E2E recommendations follow the conventions they describe.
10. With no such files, the agent infers conventions from the codebase and tickets, labels them as inferred, and asks for confirmation.
11. Adding a second tracker adapter requires no changes to the QA workflow code.

## 12. Open Questions

1. **Use cases 2 and 3**: what are they? The harness contract (§4.2) is designed for them, but their personas, tools, and approval rules need definition in follow-up specs.
2. **Interface**: CLI, web UI, or invoked from tracker comments or labels (e.g. label a ticket `needs-qa-refinement`)? Where does the draft review conversation take place?
3. **Where to write**: description sections vs. custom fields vs. a comment, per tracker; who decides, and is it per-project config?
4. **Status transitions**: what are the standard source and target statuses, and may the agent ever transition without a separate approval?
5. **Multi-repo**: tickets that span several repositories. Is one repo per session enough for v1?
6. **Who may approve**: only the invoking Requester, or any team member with tracker permissions?
7. **Large tickets**: should the agent suggest splitting an oversized ticket as part of refinement?
8. **Model and hosting**: which model(s) power the agent, and where does the harness run (local, hosted)?
9. **Confidence feature**: ship in v1 or defer to v2?

## 13. Suggested Milestones

1. **M1: Harness core**: use-case registry, sessions, approval gate, audit log.
2. **M2: Read path**: one tracker adapter (Linear or Jira), codebase access, context discovery with doc detection and fallback inference.
3. **M3: Draft and iterate**: QA persona, draft generation, feedback loop with versioning.
4. **M4: Write path**: approval-gated write-back, idempotent markers, status transitions, read-after-write check.
5. **M5: Second tracker and confidence ratings**; hardening and metrics.
