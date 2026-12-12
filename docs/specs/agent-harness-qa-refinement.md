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
2. **Developer Agent** (§9). It works only on tickets in the Jira status Ready to dev. It reviews the developer's local changes against the QA plan of the ticket, proposes the tests the ticket needs as bulleted spec assertions, and writes or updates the specs after the developer agrees. It works before the developer pushes.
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
| **Developer Agent** | Acts as a testing partner of the developer on Ready to dev tickets. Reviews the change against the QA plan, agrees spec assertions with the developer, and writes the specs (§9). | The developer runs it on the local repo before a push. This person is the *Developer*. |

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
Read: list, read, search (text and symbol), git history and blame. Use case 1 has no write access and cannot run commands. Use case 2 can also write test files in allow-listed test paths.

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

The ticket has approved acceptance criteria, edge cases, and a testing strategy (use case 1): the **QA plan**. The developer has made a change for it. The Developer Agent checks that the change is covered by tests that satisfy the ticket.

The agent does three jobs:
1. **Review.** It reviews the developer's local changes against the QA plan and finds the tests the ticket needs. Some may already exist.
2. **Agree.** It presents those tests as bulleted **spec assertions** in the harness and asks the Developer if they agree.
3. **Write.** After the Developer agrees, it creates, edits, or updates the specs in the developer's change.

The agent works on **local changes**, before the developer pushes. It does **not** review pull requests and does not use a code host.

The agent writes **test files only**. The developer writes the production code.

### 9.2 Gate: Ready to dev

The agent works only on tickets in the Jira status **Ready to dev**.

- With a ticket key: the agent reads the ticket and checks the status first. If it is not Ready to dev, the agent reports the status and stops.
- Without a key: the agent searches for tickets in Ready to dev (JQL `status = "Ready to dev"`), lists them, and asks the Developer to choose.
- If Jira is not reachable, the agent stops. It does not guess the status.

### 9.3 Inputs and outputs

**Inputs**
- The **ticket**, read through the [template markers](../templates/README.md): acceptance criteria, edge cases, testing strategy, related tickets, open questions.
- **Local changes** in the repo: uncommitted changes (staged, unstaged, untracked) and local commits not yet pushed. The base is the upstream branch, or the merge-base with the default branch if no upstream is set. If the agent cannot read the diff, it asks the Developer for the changed files or the diff.
- **Repo context**: test frameworks, layout, existing specs, fixtures, and conventions.

**Outputs**
- A list of **spec assertions**, in numbered versions.
- **Spec files** created or changed in the working tree, not committed.

**Precondition.** If the ticket has no approved acceptance criteria or no testing strategy, the agent says so and suggests the Developer runs QA refinement first. It continues only if the Developer asks, and labels its output **lower confidence**.

### 9.4 Workflow

```
 Invoke -> Gate (Ready to dev) -> Load QA plan -> Review change -> Spec assertions
                                                                        |
                                                       "Do you agree?" <-+ feedback (repeat)
                                                                        | agreed
                                                                        v
                                                     Create / edit / update specs -> Report
```

1. The Developer runs the agent and gives a ticket key, or picks one from the Ready to dev list.
2. The agent checks the status and loads the QA plan.
3. The agent reads the local changes and the existing specs. For each criterion and edge case it notes where the change implements it, which existing spec proves it, and what is missing.
4. The agent presents the spec assertions and asks the Developer if they agree.
5. The Developer gives feedback. The agent presents the full updated list as the next version, with a summary of the changes, and asks again.
6. The Developer agrees to one version.
7. The agent writes the specs and reports each assertion with `file:line`.

### 9.5 Spec assertions

One bulleted list, grouped by criterion and edge case. Each bullet is one assertion, written as the behaviour that the spec checks, and tagged:

| Tag | Meaning |
|---|---|
| `[exists]` | An existing spec covers it (`file:line`). Nothing to do. |
| `[update]` | An existing spec changes (`file:line` and the change). |
| `[new]` | A new spec (target file and test level). |

After the list: criteria the change does not implement, what is not tested and why (end-to-end: recommendation only), and questions for the Developer.

Rules:
- Each criterion and edge case that the change implements has at least one assertion that **fails if it breaks**.
- A bug ticket has a regression spec that reproduces the original failure.
- Prefer updating an existing spec to adding a near-duplicate. Do not change an existing spec unless the list says so.
- Use the lowest test level that gives enough confidence. State deviations from the testing strategy.
- Follow the repo's test conventions and reuse fixtures and helpers. Mark inferred conventions as **inferred**.

### 9.6 Writing specs

- **Scope.** The agent writes exactly the agreed version: no spec that the list does not include. A change to the list needs a new version and new agreement.
- **Quality.** Assertions check behavior, not implementation details. No sleeps, order dependence, shared state, or real network or clock.
- **Failing spec.** The agent classifies each failure: *spec defect* (it fixes the spec), *product defect* (it reports it and does not change the code), or *environment problem* (it states what is needed).
- **No commit.** The agent does not commit or push. The spec files stay uncommitted for the Developer.

### 9.7 Write access

| Action | Gate |
|---|---|
| Create or change **spec files** in the working tree | The Developer agrees to a version of the spec assertions that lists the file. Each write also needs harness approval. |
| Change the ticket (status, fields, comments) | Not allowed. The agent only reads Jira. |
| Change **production code**, commit, or push | Not allowed. |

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
1. For a ticket that is not in Ready to dev, the agent reports the status and does nothing else.
2. Without a ticket key, the agent lists the Ready to dev tickets and asks the Developer to choose.
3. For a refined ticket, the agent presents spec assertions for each criterion and edge case, each tagged `[exists]`, `[update]`, or `[new]`, or gives a reason why it has none.
4. An `[exists]` or `[update]` assertion cites the existing spec with `file:line`.
5. Each criterion that the change implements has an assertion that fails if the criterion breaks. A bug ticket has a reproducing regression spec.
6. The agent asks the Developer if they agree, and writes no spec file before the Developer agrees to a version that lists it.
7. The Developer can give feedback and get a new numbered version any number of times.
8. The written specs match the agreed version: no extra specs, and no change to an existing spec that the version does not list.
9. The agent never changes production code, the ticket, commits, or pushes.
10. The agent classifies each failing spec as spec defect, product defect, or environment problem. It changes only a spec with a spec defect.
11. If the ticket has no approved acceptance criteria, the agent says so and continues only on request, labeled lower confidence.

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
10. **End-to-end tests:** v1 writes unit and integration specs only. Does the agent write E2E specs later? With which framework?
11. **Status name:** is `Ready to dev` the same in every Jira project, or a per-project setting?
12. **Test paths:** how does the harness enforce that the agent writes only test files? Does the Developer confirm the paths at the start?
13. **Test execution:** the harness cannot run commands yet. When it can, is a sandbox required? Which runner?
14. **Ticket update:** should the agent comment on the ticket or move it (for example to In Review) after the specs are written?
15. **Cost:** what is the default token budget for each session?
16. **Stable IDs:** the assertions use AC-n and EC-n. The [ticket templates](../templates/README.md) must number criteria and edge cases (separate change). **Resolved (STOS-19):** the templates number AC-n, EC-n and Q-n; see Stable IDs in the templates README.

## 14. Milestones

**Harness and QA refinement**
1. **M1 Harness core:** use-case registry, sessions, approval gate, audit log.
2. **M2 Read path:** one tracker adapter (Linear or Jira), codebase access, context discovery with fallback inference.
3. **M3 Draft and iterate:** QA persona, draft generation, feedback loop with versions.
4. **M4 Write path:** write-back after approval, markers, status changes, read-after-write check.
5. **M5 Hardening:** second tracker, confidence ratings, metrics.

**Developer agent**
6. **M6 Read path:** Ready to dev gate, ticket and template parsing, local git reader, precondition check.
7. **M7 Spec assertions:** review of the change against the QA plan, existing-spec discovery, assertion list, agreement loop with versions.
8. **M8 Spec writing:** scoped test writer, test runner, failure classification.