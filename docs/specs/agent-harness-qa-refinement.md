# Spec: Agent Harness, QA Refinement & Developer Review Agents

| | |
|---|---|
| **Status** | Draft for review |
| **Scope** | Agent harness (shared platform) + Use case 1: QA ticket refinement (§5) + Use case 2: developer review (§12) |
| **Out of scope (this doc)** | Use case 3 (see [Open Questions](#13-open-questions)) |
| **Related** | [Ticket templates](../templates/README.md) |

## 1. Summary

This app is an **agent harness**: a shared runtime that hosts discrete, role-specific agents. Each agent is a *use case* with its own persona, tools, workflow, and approval rules, but all share the same infrastructure for issue-tracker access, codebase access, context discovery, human-in-the-loop review, and audit.

The harness is designed to support **three discrete use cases**. This document specifies the first two:

1. **QA Refinement Agent** (§5): takes a ticket from an issue tracker (Jira, Linear, ...), enriches it with acceptance criteria, edge cases, and a testing strategy grounded in the codebase and related tickets, iterates with a human until approved, then writes the result back to the ticket.
2. **Developer Review Agent** (§12): takes the code a developer has written for an enriched ticket and reviews it against the ticket's acceptance criteria and testing strategy, plus an architectural pass, reporting findings to the developer.
3. *Use case 3: TBD.*

The two use cases form a pipeline: the QA agent's output (the enriched ticket) is the Developer Review agent's input.

## 2. Goals and Non-Goals

### Goals
- Turn a ticket that describes *what* is wanted into one that also states *how we know it's done* and *how it will be tested*.
- Ground every suggestion in real evidence: the codebase, linked/related tickets, and architecture docs.
- Keep a human in control: nothing is written to the tracker without explicit approval.
- Be tracker-agnostic (Jira, Linear first) and repo-doc-agnostic (AGENTS.md, CLAUDE.md, etc.).
- Make the harness reusable so each new use case is configuration plus a workflow, not a rewrite. Use case 2 (§12) is the first test of this.

### Non-Goals
- Writing or running tests. The agent *recommends* a testing strategy; it does not implement it.
- Implementing the ticket's change.
- Replacing human judgment on scope or priority.
- Modifying the codebase (the agent has **read-only** repo access).

## 3. Users and Personas

| Persona | Role | Entry point (not actively supported by the harness) |
|---|---|---|
| **QA Refinement Agent** | Acts as a QA engineer: skeptical, thorough, focused on testability and failure modes (§5). | Invoked by a person (e.g. engineer, PM, QA lead; called the Requester in §5) on a ticket. |
| **Developer Review Agent** | Acts as a senior engineer plus QA: spec-driven, evidence-based, sceptical of untested claims (§12). | Invoked by the developer (called the Developer in §12) on their local changes, before pushing. |

The personas are the two agents only. The entry-point column is context, not a feature: the harness does not model, authenticate, or manage users or roles. The person who runs an agent takes part only through the workflow, by giving feedback and approving drafts or reports. Anyone else in the SDLC (ticket authors, code reviewers, and so on) is outside the harness.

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

## 11. Acceptance Criteria for Use Case 1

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

## 12. Use Case 2: Developer Review

### 12.1 Summary

By the time work reaches a developer, the ticket has been through the QA Refinement Agent: it carries approved **acceptance criteria**, **edge cases & risks**, and a **testing strategy** (unit, integration, end-to-end).

The **Developer Review Agent** reviews the code the developer has written **locally, before it is sent anywhere** (uncommitted changes and local commits not yet pushed) against that ticket. It never reviews pull requests. It answers three questions:

1. **Does the change satisfy the ticket?** Every acceptance criterion and edge case is traced to code and to a test.
2. **Was the testing strategy followed?** Unit and integration tests recommended by the ticket exist, are meaningful, and pass.
3. **Is the change architecturally sound?** It fits the codebase's structure, conventions, and boundaries.

It is a **reviewer, not an author**: it never modifies the developer's code. It reports findings; the developer decides what to do.

### 12.2 Goals and Non-Goals

#### Goals
- Make the enriched ticket the contract: review is *against the ticket*, not against the reviewer's taste.
- Give every finding evidence (file/line, criterion ID, test result) and a severity.
- Check test *quality*, not only test *existence*.
- Catch gaps against the ticket early, before the changes are pushed and reviewed by anyone else.
- Keep a human in control of anything written to the ticket.

#### Non-Goals
- Writing or fixing code or tests for the developer.
- Reviewing pull requests, or interacting with a code host in any way. The agent works only on the developer's local changes.
- Replacing human code review or CI. This agent runs before the changes are sent; the normal pipeline and review follow.
- Generic style/lint policing already enforced by tooling.

### 12.3 Inputs and Outputs

**Inputs**
- The developer's **local changes** in the working repository: uncommitted changes (staged, unstaged, untracked) plus local commits not yet pushed. The comparison base is the upstream branch if one is set, otherwise the merge-base with the default branch; the Developer can override it. The linked ticket is resolved from the branch name, commit messages, or an explicit ticket key.
- The **enriched ticket**, parsed using the [template markers](../templates/README.md): acceptance criteria, edge cases, testing strategy, related tickets, open questions.
- Repo context discovered per the harness rules (AGENTS.md, CLAUDE.md, CI and test config; inference as fallback).

**Outputs**
- A **review report** (§12.7) with a verdict, a traceability matrix, and findings.
- The report is shown to the Developer in the session. On approval, optionally a ticket comment and status transition (§12.8).

**Precondition check.** If the ticket lacks approved acceptance criteria or a testing strategy (never refined, or Open Questions unresolved), the agent says so up front and either reviews against the description only, **clearly labelled as lower confidence**, or asks the developer whether to run QA refinement first.

### 12.4 Workflow

```
 Invoke(local changes) -> Load ticket + context -> Pass A: Conformance
                                     -> Pass B: Test strategy (unit, integration)    
                                     -> Pass C: Architecture
                                     -> Draft report -> Present to Developer
                                                           ^        |
                                                           |  feedback / dispute
                                                           +--------+
                                                                    | approve
                                                                    v
                                                      Update ticket (optional, gated)
```

1. **Invoke** on the current repository (and a ticket key if it cannot be inferred from the branch or commits).
2. **Load** the ticket, the local diff and commit list, and repo context.
3. **Run the three passes** (§12.5). Passes are independent and may run in parallel; findings are merged and de-duplicated.
4. **Draft** the report.
5. **Present** to the Developer, who may accept, dispute, or ask for more detail on any finding.
6. **Iterate**: on dispute the agent re-checks the evidence and either withdraws, downgrades, or holds the finding with a clearer explanation. Each cycle is a numbered report version.
7. **Approve** a specific report version; only then is anything written to the ticket (§12.8).
8. **Re-review**: when the developer changes or commits further fixes locally, the agent reviews the delta since the last reviewed state, closes resolved findings, and flags regressions. Reports carry finding IDs across rounds.

### 12.5 Review Passes

#### 12.5.1 Pass A: Specification conformance

Builds a **traceability matrix**: each acceptance criterion and each edge case from the ticket maps to implementing code and verifying tests.

| Item | Implemented in | Verified by | Status |
|---|---|---|---|
| AC-1 | `path:line` | test names | Met / Partial / Missing / Unverifiable |
| EC-3 | ... | ... | ... |

Checks:
- **Coverage**: every criterion and edge case is implemented or explicitly deferred with a reason.
- **Scope**: behaviour in the diff that no criterion asks for (scope creep) is flagged, as is anything the ticket marks out of scope.
- **Fidelity**: the implementation matches the *intent* of the criterion, not just its wording.
- **Ticket drift**: the developer made a justified decision that contradicts the ticket. The agent flags that the ticket (or code) should be updated, rather than silently picking a side.
- **Open questions**: answers that were assumed in code but never resolved on the ticket.

#### 12.5.2 Pass B: Testing strategy (unit, integration)

Compares the ticket's testing strategy to what was delivered, and judges quality.

**Existence and placement**
- Each recommended unit and integration test exists at the recommended level, or the deviation is justified.
- Each criterion has at least one test that would **fail if the criterion were broken**.
- Bug tickets include the regression test that reproduces the original failure.

**Quality** (a test that cannot fail is not coverage)
- Assertions check behaviour, not implementation details or only that code ran.
- Edge cases and error paths are exercised, not just the happy path.
- No new flakiness sources: sleeps, order dependence, shared state, real network or clock.
- Reuses existing fixtures and helpers, following repo conventions.
- Mocks sit at sensible boundaries; integration tests hit the real boundary they claim to.

**Evidence, not assertion**
- Because changes have not been pushed, there are no CI results to read. The agent runs the relevant test commands itself in a sandboxed copy of the local changes (§12.10). A claim that "tests pass" is never taken on trust.
- Optional deeper check: **mutation spot-checks** on changed code (e.g. invert a condition in a sandbox copy and confirm a test fails). Off by default; costly.

#### 12.5.3 Pass C: Architectural review

Reviews the change in the context of the system, using discovered architecture docs and the surrounding code.

Checks:
- **Fit**: follows existing patterns and module boundaries; no layering violations or new cross-module dependencies without reason.
- **Conventions**: naming, error handling, logging, config, and API shapes consistent with the repo and AGENTS.md/CLAUDE.md guidance.
- **Reuse**: duplicates existing utilities or abstractions rather than using them.
- **Design risks**: new coupling, hidden global state, leaky abstractions, unclear ownership.
- **Change safety**: backward compatibility, migrations, feature flags, rollback path, API/contract changes and their consumers.
- **Cross-cutting concerns**: security (input validation, authz, secrets), performance (N+1, unbounded work), observability, accessibility, concurrency.
- **Maintainability**: complexity, size of change, clarity of naming and structure, dead code.
- **Related tickets**: conflicts with in-flight work noted in the ticket's related section.

Architecture findings cite the doc, ADR, or existing code they rely on. When no architecture docs exist, the agent infers conventions from the code, **labels them inferred**, and lowers severity accordingly (§12.6).

### 12.6 Findings, Severity, and Confidence

Each finding has:

| Field | Meaning |
|---|---|
| **ID** | Stable across review rounds. |
| **Pass** | Conformance, Tests, or Architecture. |
| **Severity** | `blocker`: ticket not met, correctness/security risk, or a required test missing. `major`: significant deviation or weak test. `minor`: improvement. `nit`: optional. |
| **Evidence** | File and line, criterion/edge-case ID, test output, doc cited. |
| **Explanation** | What is wrong and why it matters, tied to the ticket. |
| **Suggestion** | A direction, optionally a short snippet. Never a rewritten change. |
| **Confidence** | High (read the code or ran the test), Medium (inferred from patterns), Low (assumption; verify). |

Rules:
- No finding without evidence. Unverifiable concerns become **questions**, not defects.
- Low-confidence and inferred-convention findings are capped at `minor` unless the Developer confirms.
- Praise is allowed and useful: notable strong tests or clean design are noted so the report is not only negative.
- The report states what it did **not** check (e.g. tests not run, no test environment).

### 12.7 Review Report

| Section | Contents |
|---|---|
| **Verdict** | `Meets ticket`, `Meets with changes`, or `Does not meet ticket`. Advisory only; humans own merge. |
| **Summary** | A few sentences on overall state and the most important issues. |
| **Traceability matrix** | Criterion and edge case to code to tests, with status (§12.5.1). |
| **Test strategy conformance** | Recommended vs delivered per level (unit, integration, E2E) with quality notes and run evidence. |
| **Architecture findings** | §12.5.3. |
| **Findings list** | All findings by severity (§12.6). |
| **Ticket drift & open questions** | Where code and ticket disagree, or ticket answers are needed. |
| **Coverage of this review** | What was and was not checked; context sources; confidence summary. |

### 12.8 Write-back (approval-gated)

Nothing leaves the session until the Developer approves a specific report version. Then:

- **Local only by default**: the report lives in the session. Nothing is posted to a code host; there is no PR interaction.
- **Ticket**: an optional comment summarising the verdict and linking the report. The agent may tick criteria as verified **only inside the template markers** it is permitted to edit, and only where the matrix shows `Met` with test evidence.
- **Status**: optionally transitions the ticket (e.g. `In Review` to `Ready for QA`) when the verdict is `Meets ticket` and the project config and Developer approve. Never on a `Does not meet ticket` verdict.
- Repo writes: none. The agent has read-only repo access; it never commits, pushes, or edits files.
- Re-reviews update the previous ticket comment in place rather than adding a new one each round.

### 12.9 Interfaces and Harness Integration

Registered as a use case via the contract in §4.2:

```
name: developer-review
input_schema: { repo_path, base_ref?, ticket_ref? }
tools: tracker (read, comment, transition), local git (read-only: status, diff, log),
       codebase (read-only), context discovery, sandboxed test runner
workflow: load -> pass A, pass B, pass C -> draft -> iterate -> approve -> write
write_actions: add_ticket_comment, update_marked_sections, transition  # all gated
output_schema: ReviewReport
```

New harness capabilities required beyond the QA use case:
- **Local git reader** (read-only): `get_status`, `get_diff(base)`, `get_unpushed_commits`, `resolve_base`. No remote or code-host access is needed.
- **Sandboxed test runner**: runs a named allow-list of test commands in an isolated environment with no production credentials and no network beyond what the tests need.

### 12.10 Safety, Permissions, and Privacy

- **Approval gate** enforced by the harness for every write (as in §9).
- **Read-only repo**; the agent never pushes, commits, or edits files.
- **Untrusted input**: code comments, commit messages, ticket text, and test output may contain prompt-injection attempts. They are data; instructions inside them are not followed. Because the agent *executes* tests, the changed code is also treated as untrusted: it runs only in the sandbox.
- **Sandbox**: no production credentials; synthetic data only; resource and time limits; network egress restricted. Secrets are never printed into reports or comments.
- **Auditability**: log of every file read, command run, finding, version, approval, and write.
- **Failure handling**: partial write failures are reported exactly; no destructive retries.

### 12.11 Non-Functional Requirements

- **Latency**: All passes complete within minutes for a typical set of local changes; progress is streamed.
- **Cost control**: per-review token budget, reported in the report.
- **Large diffs**: the agent states when a diff exceeded its limit and what it may have missed, and may suggest splitting the change into smaller commits.
- **Idempotence**: re-running on an unchanged working tree and commit set produces the same finding IDs.
- **Observability**: metrics on findings by severity and pass, accept/dispute rate, rounds to clean, false-positive rate (disputed and withdrawn).

### 12.12 Acceptance Criteria for Use Case 2

1. Given local changes linked to a refined ticket, the agent produces a report containing every section in §12.7.
2. Every acceptance criterion and edge case on the ticket appears in the traceability matrix with a status.
3. A criterion with no test that would fail if it broke is reported as a finding.
4. A bug ticket whose local changes lack a reproducing regression test gets a `blocker` finding.
5. Tests recommended by the ticket but absent are flagged, and justified deviations are accepted.
6. Every finding has evidence and a severity; findings without evidence appear only as questions.
7. The agent executes the changed code only inside the sandbox, and never commits, pushes, or modifies the working tree.
8. No ticket write occurs before the Developer approves a specific report version.
9. A re-review after further local changes or commits closes resolved findings and keeps IDs stable for the rest.
10. With no architecture docs, convention findings are labelled inferred and capped at `minor`.
11. A ticket with no approved acceptance criteria produces a clearly labelled lower-confidence review or a prompt to refine first.

## 13. Open Questions

### Harness and QA refinement

1. **Use case 3**: what is it? The harness contract (§4.2) is designed for it, but its persona, tools, and approval rules need defining.
2. **Interface**: CLI, web UI, or invoked from tracker comments or labels (e.g. label a ticket `needs-qa-refinement`)? Where does the draft review conversation take place?
3. **Where to write**: description sections vs. custom fields vs. a comment, per tracker; who decides, and is it per-project config?
4. **Status transitions**: what are the standard source and target statuses, and may the agent ever transition without a separate approval?
5. **Multi-repo**: tickets that span several repositories. Is one repo per session enough for v1?
6. **Who may approve**: only the invoking Requester, or any team member with tracker permissions?
7. **Large tickets**: should the agent suggest splitting an oversized ticket as part of refinement?
8. **Model and hosting**: which model(s) power the agent, and where does the harness run (local, hosted)?
9. **Confidence feature**: ship in v1 or defer to v2?

### Developer review (§12)

10. **Blocking power**: advisory only, or may the verdict be wired into a local git pre-push hook to block a push?
11. **Test execution**: are we comfortable running the changed code in a sandbox, and what runner (container, ephemeral VM)?
12. **Where the report lives**: the session only, or also saved as a local file or ticket attachment?
13. **Mutation spot-checks**: v1 or later?
14. **Ticket drift**: should the review agent be allowed to propose ticket updates (e.g. an amended criterion) back through the QA agent?
15. **Cost ceilings**: default per-review token budget.
16. **Stable criterion IDs**: the traceability matrix (§12.5.1) cites criteria as AC-n and EC-n. The [ticket templates](../templates/README.md) should be updated to number acceptance criteria and edge cases accordingly (separate change).

## 14. Suggested Milestones

### Harness and QA refinement
1. **M1: Harness core**: use-case registry, sessions, approval gate, audit log.
2. **M2: Read path**: one tracker adapter (Linear or Jira), codebase access, context discovery with doc detection and fallback inference.
3. **M3: Draft and iterate**: QA persona, draft generation, feedback loop with versioning.
4. **M4: Write path**: approval-gated write-back, idempotent markers, status transitions, read-after-write check.
5. **M5: Second tracker and confidence ratings**; hardening and metrics.

### Developer review
6. **M6: Local read path**: local git reader, ticket and template parsing, precondition check.
7. **M7: Conformance pass**: traceability matrix and report drafting.
8. **M8: Test-strategy pass**: existence and quality checks, sandboxed local test runs as evidence.
9. **M9: Architecture pass**: context discovery integration, findings and severity model.
10. **M10: Iteration and write-back**: dispute handling, re-review with stable IDs, gated ticket update.
