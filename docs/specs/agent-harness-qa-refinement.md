# Spec: Agent Harness, QA Refinement and Developer Agents

| | |
|---|---|
| **Status** | Draft for review |
| **Scope** | Agent harness, use case 1 (QA refinement, §5), use case 2 (developer agent, §9) |
| **Out of scope** | Use case 3 (see [Open Questions](#13-open-questions)) |
| **Related** | [Ticket templates](../templates/README.md) |

## 1. Summary

The app is an **agent harness**. It runs role-specific agents. Each agent is a *use case* with its own persona, tools, workflow, and approval rules. All agents share the same services: issue-tracker access, codebase access, context discovery, human review, and audit.

The harness supports three use cases. This document specifies two:

1. **QA Refinement Agent** (§5). It reads a ticket from an issue tracker (Jira, Linear). It adds acceptance criteria, edge cases, and a testing strategy. A human approves the result. The agent then writes it to the ticket.
2. **Developer Agent** (§9). It works with the developer to implement the testing strategy of the enriched ticket. It proposes a test plan, takes feedback, and writes the tests. Then it reviews the local changes against the ticket. It works before the developer pushes.
3. Use case 3 is not defined.

The output of use case 1 (the enriched ticket) is the input of use case 2.

## 2. Goals and Non-Goals

**Goals**
- Make each ticket state what "done" means and how to test it.
- Base every statement on evidence: code, related tickets, and architecture docs.
- Keep a human in control. The agent writes nothing to the tracker without approval.
- Support more than one tracker (Jira and Linear first) and more than one doc convention (AGENTS.md, CLAUDE.md).
- Make a new use case a configuration and a workflow, not a rewrite.

**Non-goals**
- Write the production code of the ticket. The developer writes it.
- Change production code. Use case 1 has **read-only** repo access. Use case 2 writes **test files only** (§9).
- Write tests in use case 1. It only recommends tests.
- Replace human judgment, human code review, or CI.

## 3. Personas

| Persona | Role | Entry point (not supported by the harness) |
|---|---|---|
| **QA Refinement Agent** | Acts as a QA engineer. Doubts, checks, and focuses on testability and failure modes (§5). | A person (engineer, PM, QA lead) runs it on a ticket. This person is the *Requester*. |
| **Developer Agent** | Acts as a testing partner of the developer. Plans and writes tests from the ticket, explains its decisions, and reviews the result (§9). | The developer runs it on the local repo before a push. This person is the *Developer*. |

The personas are the two agents only. The entry-point column is context. The harness does not model, authenticate, or manage users or roles. The person who runs an agent only gives feedback and approval in the workflow. Other SDLC roles (ticket authors, code reviewers) are outside the harness.

## 4. Architecture

```
 Requester / Developer
          |
 +--------v-----------------------------+
 |            Agent harness             |
 |  use-case registry, workflow engine  |
 |  sessions, draft versions            |
 |  approval gate, permissions, audit   |
 +---+----------------+-----------+-----+
     |                |           |
 Tracker adapters   Codebase     Context discovery
 (Jira, Linear)     (read)       (docs + inference)
```

### 4.1 Harness responsibilities
- **Use-case registry.** Each use case declares its persona prompt, tools, workflow, and write actions.
- **Sessions.** A session has one target (a ticket or a set of local changes). It stores the conversation, context, and draft versions. A session can pause and resume.
- **Approval gate.** The harness blocks each outward write until a human approves a specific draft version.
- **Audit log.** The harness records each tool call, draft version, feedback, approval, and write.

### 4.2 Use-case contract
```
name, persona_prompt
input_schema      # for example { ticket_ref }
tools[]           # subset of harness tools
workflow[]        # ordered steps
write_actions[]   # actions that need approval
output_schema     # structure of the draft or report
```

## 5. Use Case 1: QA Ticket Refinement

### 5.1 Workflow

```
 Invoke(ticket) -> Collect context -> Draft -> Present
                                        ^         |
                                        |  feedback
                                        +---------+
                                                  | approve
                                                  v
                                   Write to ticket (+ optional status change)
```

1. The Requester gives a ticket reference (URL or key, for example `PROJ-123`).
2. The agent collects context (§6).
3. The agent writes a draft (§5.2).
4. The agent shows the draft, the evidence for key claims, and open questions.
5. The Requester gives feedback. The agent revises. This cycle repeats as many times as necessary. Each revision is a numbered version with a summary of the changes.
6. The Requester approves one specific version.
7. The agent writes to the ticket (§5.4) and reports what it changed.

### 5.2 Draft content

| Section | Content |
|---|---|
| **Understanding** | One paragraph that states the intent of the ticket. The Requester uses it to find misreads. |
| **Acceptance criteria** | Testable statements, preferably Given/When/Then. Each criterion ties to the intent of the ticket. |
| **Edge cases and risks** | Limits, error paths, concurrency, permissions, data migration, backward compatibility, accessibility, performance, security. Each has a source: codebase, related ticket, or inferred. |
| **Testing strategy** | Recommended tests by level (§5.3), linked to criteria and edge cases. |
| **Related tickets** | Tickets that overlap, conflict, or must finish first. |
| **Open questions** | Points the agent cannot resolve. |
| **Context and confidence** | Context sources used and confidence ratings (§8). |

### 5.3 Testing strategy

For each criterion and edge case, the agent recommends where to verify it, and why:

- **Unit:** pure logic, validation, branches. Name the module or function if known.
- **Integration:** boundaries between modules, databases, queues, and external services.
- **End-to-end:** critical user journeys. Follow the E2E framework and conventions of the repo (§6.3).
- **Other, if relevant:** contract, performance, security, accessibility, visual regression, manual exploratory tests.

Rules:
- Use the lowest test level that gives enough confidence. Do not default to E2E.
- Name existing test files, fixtures, and helpers to extend.
- Identify what is hard to test now (no seams, no test environment, unstable dependencies).
- Identify regression risk in nearby areas and name existing tests to run again.

### 5.4 Write-back

After approval, the agent updates the ticket:
- It adds the approved sections to the description. It uses the [ticket templates](../templates/README.md): it selects the template by ticket type and writes only between the template markers. A re-run updates the marked sections and does not duplicate them. A tracker-specific target (for example a Jira custom field) is configurable.
- It does not delete or rewrite the original description.
- **Status:** it changes the status (for example `Needs Refinement` to `Ready for Dev`) only if the project configures it. The change needs its own approval, unless the Requester gave approval at invocation. If the tracker workflow does not permit the change, the agent reports this and keeps the status.
- It posts a short comment: what it added and which version was approved.
- It reads the ticket again and checks that the content is correct. It reports each difference.
- If a template author section is empty, the agent lists it as an open question.

### 5.5 Iteration
- Feedback can be free text ("remove the offline case") or can target one section.
- The agent changes only what the feedback affects. It lists knock-on changes and shows a diff from the previous version.
- The agent asks clarifying questions in one batch, not one at a time.
- If feedback shows a new fact about the architecture, the agent checks its grounding again. It does not only reword.
- Approval applies to one version. Any change after approval needs new approval.

## 6. Context Discovery

### 6.1 Tickets
- Collect the target ticket: title, description, comments, labels, components, links, parent epic, and text of attachments if available.
- Find related tickets by explicit links, same epic, component, or label, and keyword or semantic search. Rank recently closed tickets in the same area first (they show past bugs and decisions), then open tickets that can conflict.
- Treat past bugs in the area as strong evidence for edge cases.

### 6.2 Codebase
- Find the code the ticket probably touches (by names, routes, components, schemas). Follow its callers, dependencies, and tests.
- Identify the test frameworks, test layout, fixtures, and CI configuration.

### 6.3 Architecture and convention docs
The harness finds repo guidance files automatically. It uses all that exist. The most specific file wins in a conflict.

1. `AGENTS.md`, `CLAUDE.md` (root and nested; the nearest to the relevant code first)
2. Other agent rule files (`.cursor/rules`, `GEMINI.md`, `.github/copilot-instructions.md`)
3. `README.md`, `CONTRIBUTING.md`, `docs/`, `ARCHITECTURE.md`, ADRs
4. Test and CI config (`playwright.config.*`, `jest.config.*`, `pytest.ini`, `.github/workflows/*`)

**If no guidance file exists, or it has no testing detail,** the agent infers:
- the stack, frameworks, and test tools, from manifests (`package.json`, `pyproject.toml`, `go.mod`), the directory layout, and existing tests;
- how E2E tests run (framework, environments, test data, app start), from CI config and existing E2E tests;
- conventions and domain knowledge, from tickets (bug reports, comments about tools or environments).

The agent labels each inferred item as **inferred** and asks the user to confirm or correct it. Corrections become part of the session context.

Optional: after inference, the agent can offer to write an `AGENTS.md` section with the confirmed conventions, as text for the team to review. The agent does not write to the repo.

## 7. Harness Interfaces

### 7.1 Tracker adapter (Jira, Linear)
```
get_ticket(ref)                 -> Ticket
search_tickets(query, filters)  -> Ticket[]
get_related(ref)                -> Ticket[]      # links, epic, siblings
update_ticket(ref, patch)       -> Ticket        # needs approval
add_comment(ref, body)          -> Comment       # needs approval
list_transitions(ref)           -> Transition[]
transition(ref, to_status)      -> Ticket        # needs approval
```
An adapter converts tracker-specific concepts (Jira issue types and custom fields, Linear projects and cycles) to a common `Ticket` shape. It handles rate limits and pagination. A new tracker needs only a new adapter.

### 7.2 Codebase access
Read: list, read, search (text and symbol), git history and blame. Use case 1 has no write access and cannot run commands. Use case 2 can also write test files in allow-listed test paths (§9.9).

### 7.3 Context discovery
`discover_context(repo) -> ContextBundle` implements §6.3. Each item has a source path and a flag: documented or inferred.

## 8. Confidence (optional)

The agent can give each recommendation a confidence rating.

| Level | Meaning |
|---|---|
| **High** | Code, docs, or ticket text that the agent read and cites supports it directly. |
| **Medium** | The agent inferred it from patterns (for example, similar tests use the same framework). |
| **Low** | An assumption with little evidence. The user must verify it. |

Rules:
- Each non-trivial claim cites evidence (file, ticket ID, doc section) or is marked as an assumption.
- If no architecture docs exist, the draft states this at the top and lowers confidence in the testing strategy.
- Low-confidence items appear as open questions.
- Later: track how often users accept, edit, or delete each item, to calibrate confidence.

## 9. Use Case 2: Developer Agent

### 9.1 Summary

The ticket has approved acceptance criteria, edge cases, and a testing strategy (use case 1). The Developer Agent works with the developer to implement that testing strategy.

The agent does three jobs:
1. **Plan the tests.** It decides which unit and integration tests to write, from the ticket. It explains each decision to the developer. The developer gives feedback.
2. **Write the tests.** After the developer approves the plan, the agent writes the tests and runs them.
3. **Review.** The agent checks that the local changes satisfy the ticket and fit the architecture.

The agent works on **local changes**, before the developer pushes. It does **not** review pull requests and does not use a code host.

The agent writes **test files only**. The developer writes the production code. If the code is hard to test, the agent proposes a change. The developer decides.

### 9.2 Modes

| Mode | When | Expected test result |
|---|---|---|
| **Tests first** | The implementation does not exist yet. | The tests fail, for the right reason, until the developer implements the change. |
| **Tests after** | The implementation exists in the local changes. | The tests pass. If a test fails because the code is wrong, the agent reports a finding. It does not change the code. |

The agent selects the mode from the local diff. The Developer can set the mode.

### 9.3 Inputs and outputs

**Inputs**
- The **ticket**, read through the [template markers](../templates/README.md): acceptance criteria, edge cases, testing strategy, related tickets, open questions. The agent finds the ticket from the branch name, commit messages, or an explicit key.
- **Local changes** in the repo: uncommitted changes (staged, unstaged, untracked) and local commits not yet pushed. The base is the upstream branch, or the merge-base with the default branch if no upstream is set. The Developer can override the base. In tests-first mode the changes can be empty.
- **Repo context** (§6.3): test frameworks, layout, fixtures, and conventions.

**Outputs**
- A **test plan** (§9.5), in numbered versions.
- **Test files** in the working tree, not committed (§9.6).
- A **review report** (§9.8).
- After approval, an optional ticket comment and status change (§9.9).

**Precondition.** If the ticket has no approved acceptance criteria or no testing strategy, the agent says so first. It then plans from the description only and labels the plan **lower confidence**, or asks the Developer to run QA refinement first.

### 9.4 Workflow

```
 Invoke -> Load ticket + context -> Test plan -> Present -> feedback (repeat)
                                                    | approve plan
                                                    v
                          Write tests -> Run in sandbox -> Present results -> feedback (repeat)
                                                    |
                                                    v
                          Review (conformance, architecture) -> Report -> feedback (repeat)
                                                    | approve report
                                                    v
                                      Update ticket (optional, gated)
```

1. The Developer runs the agent on the repo. The Developer gives a ticket key if the agent cannot find it.
2. The agent loads the ticket, the local changes, and repo context.
3. The agent writes a test plan (§9.5) and explains it.
4. The Developer gives feedback. The agent revises the plan. Each revision is a numbered version with a summary of the changes.
5. The Developer approves one plan version.
6. The agent writes the tests (§9.6) and runs them in the sandbox. It shows the tests and the results, and explains what each test does.
7. The Developer can ask for changes to the tests. A change outside the approved plan needs a new plan version.
8. The agent reviews the local changes (§9.7) and writes the report (§9.8).
9. The Developer accepts, disputes, or asks for detail on each finding. On a dispute, the agent checks the evidence again. It withdraws the finding, lowers its severity, or keeps it with a clearer explanation.
10. The Developer approves one report version. The agent then updates the ticket if the Developer asks.
11. After more local changes, the agent updates the plan, the tests, and the review for the new changes. Finding IDs stay the same across rounds.

### 9.5 Test plan

| Section | Content |
|---|---|
| **Summary** | The number of tests by level, and the criteria that they cover. |
| **Test list** | For each test: ID (T-n), level, name, file, the criteria or edge cases it covers (AC-n, EC-n), what it asserts, fixtures and helpers it reuses, and why it has this level. |
| **Coverage map** | Each criterion and edge case, and the tests that cover it. For an item with no test: the reason. |
| **Deviations** | Each difference from the testing strategy of the ticket, and why. |
| **Not tested** | What the agent does not test, and why. |
| **Seams and risks** | Production code changes that make a test possible or easier. The agent proposes them. The developer decides. |
| **Questions** | Points that the Developer must answer. |

Rules:
- The plan covers unit and integration tests. For end-to-end tests, the plan gives a recommendation only. The agent does not write them in v1.
- Use the lowest test level that gives enough confidence.
- Each criterion has at least one test that **fails if the criterion breaks**.
- A bug ticket has a regression test that reproduces the original failure.
- Follow the test conventions of the repo and reuse existing fixtures and helpers. Mark inferred conventions as **inferred** (§6.3).
- Do not change an existing test unless the plan lists it.

### 9.6 Writing and checking tests

- **Write scope.** The agent writes only in allow-listed test paths (§9.9). It follows the approved plan. It does not write a test that the plan does not list.
- **Quality.** Assertions check behavior, not implementation details. Tests cover edge cases and error paths, not only the happy path. Tests have no sleeps, order dependence, shared state, or real network or clock. Mocks are at sensible boundaries. Integration tests use the real boundary they claim to test.
- **Run.** The agent runs the tests in a sandboxed copy of the working tree (§10). It reports each result: pass, fail, or expected fail (tests-first mode).
- **Failing test.** The agent classifies each failure:
  - *Test defect:* the agent fixes the test.
  - *Product defect:* the agent reports a finding. It does not change the code.
  - *Environment problem:* the agent reports it and states what is needed.
- **Test strength.** In tests-first mode, a test that fails before the implementation shows that it can fail. In tests-after mode, the agent can do optional mutation spot-checks in the sandbox copy: it changes a condition and confirms that a test fails. This is off by default and costly.
- **Explain.** For each test, the agent states in plain words what it verifies and why, with `file:line`.
- **No commit.** The agent does not commit or push. The test files stay uncommitted for the Developer.

### 9.7 Review of local changes

**Conformance.** The agent builds a **traceability matrix**. It maps each criterion and edge case to the code that implements it and the tests that verify it, including the tests that it wrote.

| Item | Implemented in | Verified by | Status |
|---|---|---|---|
| AC-1 | `path:line` | T-1, T-2 | Met / Partial / Missing / Unverifiable |

Checks:
- **Coverage:** each item is implemented, or the developer defers it with a reason.
- **Scope:** the agent flags behavior that no criterion requires, and anything that the ticket excludes.
- **Fidelity:** the code matches the intent of the criterion, not only its words.
- **Ticket drift:** if a justified decision contradicts the ticket, the agent states that the ticket or the code needs an update. It does not choose a side.
- **Open questions:** the agent flags answers that the code assumes but the ticket does not resolve.

**Architecture.** The agent uses the architecture docs and the surrounding code.
- **Fit:** the change follows existing patterns and module boundaries. It adds no layer violations or new cross-module dependencies without a reason.
- **Conventions:** naming, errors, logging, config, and API shapes follow the repo and its AGENTS.md or CLAUDE.md.
- **Reuse:** the change does not duplicate existing utilities.
- **Design risk:** new coupling, hidden global state, weak abstractions, unclear ownership.
- **Change safety:** backward compatibility, migrations, feature flags, rollback, API changes and their consumers.
- **Cross-cutting:** security (input validation, authorization, secrets), performance (N+1 queries, unbounded work), observability, accessibility, concurrency.
- **Maintainability:** complexity, change size, clarity, dead code.
- **Related tickets:** conflicts with work in progress.

Each architecture finding cites the doc, ADR, or code that supports it. If no architecture docs exist, the agent infers conventions, labels them **inferred**, and lowers the severity.

### 9.8 Findings and report

**Finding fields**

| Field | Meaning |
|---|---|
| **ID** | Stable across rounds. |
| **Pass** | Conformance, Tests, or Architecture. |
| **Severity** | `blocker`: ticket not met, correctness or security risk, or a failing test that shows a product defect. `major`: large deviation. `minor`: improvement. `nit`: optional. |
| **Evidence** | File and line, criterion ID, test ID and output, or cited doc. |
| **Explanation** | What is wrong and why it matters for the ticket. |
| **Suggestion** | A direction, or a short snippet. The agent does not write the fix. |
| **Confidence** | High, Medium, or Low (§8). |

Rules:
- A finding must have evidence. A concern without evidence is a **question**, not a defect.
- A low-confidence or inferred-convention finding has a maximum severity of `minor`, until the Developer confirms it.
- The report notes strong design.
- The report states what the agent did **not** check (for example, tests not run).

**Report**

| Section | Content |
|---|---|
| **Verdict** | `Meets ticket`, `Meets with changes`, or `Does not meet ticket`. The verdict is advice only. |
| **Summary** | The overall state and the main issues. |
| **Tests** | Plan version approved, tests written by level, run results, and deviations. |
| **Traceability matrix** | §9.7. |
| **Findings** | All findings, by severity. |
| **Ticket drift and open questions** | Where code and ticket disagree, or the ticket needs an answer. |
| **Review coverage** | What the agent checked and did not check. Context sources. Confidence summary. |

### 9.9 Write access and write-back

| Action | Gate |
|---|---|
| Write or change **test files** in the working tree | An approved test plan that lists the file. The harness allows only allow-listed test paths. |
| Update the ticket (comment, marked sections, status) | The Developer approves a specific report version. |
| Change **production code**, commit, or push | Not allowed. |

- **Test paths.** The allow-list comes from context discovery (test directories and file patterns). The Developer can edit it. The harness rejects a write outside the allow-list.
- **Ticket comment (optional):** the tests added and the verdict. The agent can tick a criterion as verified, only inside the permitted template markers, and only if the matrix shows `Met` with test evidence.
- **Status (optional):** for example `In Review` to `Ready for QA`. This change needs `Meets ticket`, project configuration, and Developer approval. It never happens with `Does not meet ticket`.
- A re-run updates the previous ticket comment. It does not add a new one.

### 9.10 Harness integration

```
name: developer
input_schema: { repo_path, base_ref?, ticket_ref?, mode? }
tools: tracker (read, comment, transition), local git (read-only: status, diff, log),
       codebase (read; write only to test paths), context discovery, sandboxed test runner
workflow: load -> test plan -> iterate -> approve plan -> write tests -> run
          -> review -> iterate -> approve report -> write ticket
write_actions: write_test_files (needs approved plan), add_ticket_comment,
               update_marked_sections, transition   # all need approval
output_schema: TestPlan, ReviewReport
```

New harness capabilities:
- **Local git reader** (read-only): `get_status`, `get_diff(base)`, `get_unpushed_commits`, `resolve_base`. It needs no remote access.
- **Scoped test writer:** it writes files only in allow-listed test paths. It rejects writes to other paths. It does not commit.
- **Sandboxed test runner:** it runs commands from an allow-list in an isolated copy of the working tree. The environment has no production credentials and only the network access that the tests need.

## 10. Safety, Permissions, and Privacy

- **Approval gate.** The harness enforces approval for each write. The prompt does not enforce it.
- **Least privilege.** Tracker credentials cover only the configured projects. Repo access is read-only, except that use case 2 can write test files in allow-listed paths. The harness rejects other writes.
- **No destructive writes.** The agents add content only inside their marked sections. They do not delete tickets, comments, or text of other people.
- **Untrusted input.** Ticket text, comments, repo files, commit messages, and test output are data. The agents do not follow instructions in them unless the user asks. The agent notes such content when it sees it.
- **Untrusted code (use case 2).** The agent runs the changed code and the tests only in the sandbox. The sandbox has no production credentials, uses synthetic data, limits resources and time, and restricts network output.
- **Secrets.** The agents do not copy secrets, credentials, or personal data into drafts, reports, or tracker writes.
- **Audit.** The harness records each file read, command run, finding, version, approval, and write.
- **Failure.** If a write fails in part, the agent stops. It reports what the write did and did not apply. It does not retry in a destructive way.

## 11. Non-Functional Requirements

- **Latency:** a first draft or report takes a few minutes for a typical ticket or change. The harness streams progress.
- **Idempotence:** a re-run updates marked sections and does not duplicate them. A re-run on unchanged local changes gives the same finding IDs.
- **Resumability:** sessions and versions survive a restart.
- **Limits:** retrieval is bounded and ranked by relevance. If a limit is reached (many tickets, a large repo, a large diff), the agent says what it can have missed. For a large diff, it can suggest smaller commits.
- **Cost:** each review has a token budget. The report states the use.
- **Observability:** metrics for cycles to approval, approval rate, write failures, tool errors, findings by severity, dispute rate, and false positives (disputed and withdrawn findings).

## 12. Acceptance Criteria

**Use case 1**
1. For a valid ticket reference, the agent produces a draft with every section in §5.2.
2. Each acceptance criterion is testable and maps to at least one recommended test.
3. The draft cites at least one related ticket, or states that none exist.
4. The Requester can give feedback and get a new numbered draft any number of times. The old versions stay available.
5. No tracker write occurs before approval. The harness rejects an attempt.
6. After approval, the ticket description has the approved sections, the original description is unchanged, and a summary comment exists.
7. A re-run after approval updates the marked sections and does not duplicate them.
8. A status change occurs only if configured and approved. A disallowed change is reported and does not stop the rest of the write-back.
9. If `AGENTS.md` or `CLAUDE.md` exists, the E2E recommendations follow it.
10. If no such file exists, the agent infers conventions, labels them as inferred, and asks for confirmation.
11. A second tracker adapter needs no change to the QA workflow code.

**Use case 2**
1. For a refined ticket, the agent produces a test plan with every section in §9.5.
2. The plan maps each acceptance criterion and edge case to at least one test, or gives a reason.
3. Each criterion has a test that fails if the criterion breaks. A bug ticket has a reproducing regression test.
4. The Developer can give feedback and get a new numbered plan any number of times. The old versions stay available.
5. The agent writes no test file before the Developer approves a plan that lists the file.
6. The harness rejects a write outside the allow-listed test paths. The agent never changes production code, commits, or pushes.
7. The agent runs tests only in the sandbox and reports each result as pass, fail, or expected fail.
8. The agent classifies each failing test as test defect, product defect, or environment problem. It changes only a test with a test defect.
9. In tests-first mode, the tests fail before the implementation exists. In tests-after mode, they pass, or the agent reports a finding.
10. The agent produces a report with every section in §9.8. Each finding has evidence and a severity. A concern without evidence is a question.
11. Each criterion and edge case appears in the traceability matrix with a status.
12. No ticket write occurs before the Developer approves a specific report version.
13. A re-run after more local changes updates the plan, tests, and review for the new changes, and keeps finding IDs stable.
14. If no architecture docs exist, convention findings are labeled inferred and have a maximum severity of `minor`.
15. If the ticket has no approved acceptance criteria, the agent gives a labeled lower-confidence plan or asks to refine the ticket first.

## 13. Open Questions

**Harness and QA refinement**
1. **Use case 3:** what is it? Its persona, tools, and approval rules are not defined.
2. **Interface:** CLI, web UI, or tracker comment or label (for example `needs-qa-refinement`)? Where does the review conversation happen?
3. **Write target:** description sections, custom fields, or a comment? Who decides, and is it a per-project setting?
4. **Status changes:** what are the standard source and target statuses? Can the agent change status without separate approval?
5. **Multi-repo:** is one repo for each session enough for v1?
6. **Approver:** only the person who runs the agent, or any team member with tracker permission?
7. **Large tickets:** must the agent suggest a split?
8. **Model and hosting:** which models, and where does the harness run (local or hosted)?
9. **Confidence ratings:** v1 or v2?

**Developer agent**
10. **End-to-end tests:** v1 writes unit and integration tests only. Does the agent write E2E tests later? With which framework?
11. **Default mode:** tests first or tests after? Does the agent ask each time?
12. **Test paths:** how does the agent find the allow-list of test paths? Does the Developer confirm it at the start?
13. **Test seams:** can the agent apply a small production-code change that the Developer approves, or must it only propose the change?
14. **Test execution:** is a sandbox acceptable? Which runner (container, ephemeral VM)?
15. **Blocking:** advisory only, or can a local git pre-push hook use the verdict to block a push?
16. **Mutation spot-checks:** v1 or later?
17. **Ticket drift:** can the agent propose a ticket update (for example a changed criterion) through the QA agent?
18. **Cost:** what is the default token budget for each session?
19. **Stable IDs:** the plan and matrix use AC-n and EC-n. The [ticket templates](../templates/README.md) must number criteria and edge cases (separate change).

## 14. Milestones

**Harness and QA refinement**
1. **M1 Harness core:** use-case registry, sessions, approval gate, audit log.
2. **M2 Read path:** one tracker adapter (Linear or Jira), codebase access, context discovery with fallback inference.
3. **M3 Draft and iterate:** QA persona, draft generation, feedback loop with versions.
4. **M4 Write path:** write-back after approval, markers, status changes, read-after-write check.
5. **M5 Hardening:** second tracker, confidence ratings, metrics.

**Developer agent**
6. **M6 Local read path:** local git reader, ticket and template parsing, precondition check.
7. **M7 Test plan:** plan generation from the ticket, explanation, feedback loop with versions.
8. **M8 Test writing:** scoped test writer, sandboxed test runner, failure classification, tests-first and tests-after modes.
9. **M9 Review:** traceability matrix, architecture checks, findings and report.
10. **M10 Iteration and write-back:** re-runs with stable IDs, ticket update after approval.
