# Spec: Developer Review Agent

| | |
|---|---|
| **Status** | Draft for review |
| **Scope** | Use case 2 on the agent harness: review of developer-written code against an enriched ticket |
| **Depends on** | [Agent Harness & QA Refinement spec](./agent-harness-qa-refinement.md) (harness, tracker adapters, context discovery, approval gate), [Ticket templates](../templates/README.md) |

## 1. Summary

By the time work reaches a developer, the ticket has been through the QA Refinement Agent: it carries approved **acceptance criteria**, **edge cases & risks**, and a **testing strategy** (unit, integration, end-to-end/agentic).

The **Developer Review Agent** reviews the code the developer has written (a branch or pull request) against that ticket. It answers three questions:

1. **Does the change satisfy the ticket?** Every acceptance criterion and edge case is traced to code and to a test.
2. **Was the testing strategy followed?** Unit, integration, and agentic tests recommended by the ticket exist, are meaningful, and pass.
3. **Is the change architecturally sound?** It fits the codebase's structure, conventions, and boundaries.

It is a **reviewer, not an author**: it never modifies the developer's code. It reports findings; the developer decides what to do.

## 2. Goals and Non-Goals

### Goals
- Make the enriched ticket the contract: review is *against the ticket*, not against the reviewer's taste.
- Give every finding evidence (file/line, criterion ID, test result) and a severity.
- Check test *quality*, not only test *existence*.
- Use agentic testing where it earns its place (§6.3), without making it a per-commit CI cost.
- Keep a human in control of what is posted to the pull request and the ticket.

### Non-Goals
- Writing or fixing code or tests for the developer.
- Replacing human code review. This agent is an additional reviewer; humans still approve merges.
- Replacing deterministic CI. Agentic runs sit on top of the test stack, not instead of it.
- Generic style/lint policing already enforced by tooling.

## 3. Personas

| Persona | Role |
|---|---|
| **Developer** (human) | Wrote the change; invokes the agent, reads findings, responds, fixes. |
| **Human reviewer** (human) | Optional; may consume the agent's report to focus their own review. |
| **Developer Review Agent** | Acts as a senior engineer plus QA: spec-driven, evidence-based, sceptical of untested claims. |

## 4. Inputs and Outputs

**Inputs**
- A **pull request or branch** (diff, commits, CI results) linked to a ticket. The ticket is resolved from the PR description, branch name, or explicit reference.
- The **enriched ticket**, parsed using the [template markers](../templates/README.md): acceptance criteria, edge cases, testing strategy, related tickets, open questions.
- Repo context discovered per the harness rules (AGENTS.md, CLAUDE.md, CI and test config; inference as fallback).

**Outputs**
- A **review report** (§8) with a verdict, a traceability matrix, and findings.
- On approval: PR comments, and optionally a ticket comment and status transition (§9).

**Precondition check.** If the ticket lacks approved acceptance criteria or a testing strategy (never refined, or Open Questions unresolved), the agent says so up front and either reviews against the description only, **clearly labelled as lower confidence**, or asks the developer whether to run QA refinement first.

## 5. Workflow

```
 Invoke(PR) -> Load ticket + context -> Pass A: Conformance
                                     -> Pass B: Test strategy (unit, integration, agentic)
                                     -> Pass C: Architecture
                                     -> Draft report -> Present to Developer
                                                           ^        |
                                                           |  feedback / dispute
                                                           +--------+
                                                                    | approve
                                                                    v
                                                      Post to PR / ticket (gated)
```

1. **Invoke** with a PR URL or branch (and ticket key if it cannot be inferred).
2. **Load** the ticket, the diff, CI results, and repo context.
3. **Run the three passes** (§6). Passes are independent and may run in parallel; findings are merged and de-duplicated.
4. **Draft** the report.
5. **Present** to the Developer, who may accept, dispute, or ask for more detail on any finding.
6. **Iterate**: on dispute the agent re-checks the evidence and either withdraws, downgrades, or holds the finding with a clearer explanation. Each cycle is a numbered report version.
7. **Approve** a specific report version; only then are comments posted (§9).
8. **Re-review**: when the developer pushes fixes, the agent reviews the delta, closes resolved findings, and flags regressions. Reports carry finding IDs across rounds.

## 6. Review Passes

### 6.1 Pass A: Specification conformance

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

### 6.2 Pass B: Testing strategy (unit, integration)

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
- The agent reads CI results and, where permitted, runs the relevant test commands in a sandbox (§11). A claim that "tests pass" is never taken on trust.
- Optional deeper check: **mutation spot-checks** on changed code (e.g. invert a condition in a sandbox copy and confirm a test fails). Off by default; costly.

### 6.3 Pass B (continued): Agentic testing

Agentic testing is the **exploratory layer at the top of the test stack**, alongside unit, integration, and deterministic E2E. This spec adopts the framing from Slack Engineering's [Agentic Testing: Where Agents Fit in the E2E Testing Stack](https://slack.engineering/agentic-testing-where-agents-fit-in-the-e2e-testing-stack/):

> Tests enforce journeys. Agents verify goals.

A deterministic test replays a fixed click-and-assert sequence. An agent is given a **goal** and adapts its path to reach it. The two are complementary, not substitutes.

**Principles drawn from the article**

| Principle | Implication for this agent |
|---|---|
| Deterministic tests remain the CI foundation: fast, cheap, repeatable. | The agent never proposes agentic tests as a replacement for E2E tests that can be deterministic. A failing or missing deterministic regression test is a finding on its own. |
| Agents add exploration, flaky-flow debugging, and production-bug reproduction. | Agentic runs are targeted at those cases, not run on every commit. |
| Goals can be expressed in natural language or structured YAML; YAML makes the action-to-instruction mapping explicit. | Agentic scenarios live in the repo in a structured, goal-oriented format (§6.3.2). |
| In Slack's experiment, agent runs through Playwright MCP were the most reliable agentic option; most agent failures were in the execution layer (auth, timing, session), not reasoning. | Prefer structured browser tooling (e.g. Playwright MCP) over shell-driven browsing; when a run fails, classify the cause (§6.3.4) before blaming the change. |
| Agent runs took several minutes and cost roughly $15-30 each in that experiment, driven by re-sent context such as accessibility snapshots. | Agentic runs are gated by cost and trigger rules (§6.3.3). The numbers are Slack's, for their flows and models; treat them as an order-of-magnitude warning and measure locally. |
| Only about 20% of runs followed the same action sequence. | Pass/fail is judged on **goal outcome and assertions**, not on matching a path. |
| Experiments used non-production workspaces and data. | Agentic runs only target sandbox or ephemeral environments with synthetic data (§11). |

#### 6.3.1 When agentic testing is in scope

The agent decides from the ticket's testing strategy and the diff. Agentic verification is appropriate when the change:
- alters a **user-facing, multi-step journey** where the interaction path may legitimately vary;
- has acceptance criteria phrased as **goals** ("a user can find a message by searching...") rather than precise UI steps;
- fixes a **flaky or hard-to-reproduce** UI bug that deterministic tests have not captured;
- needs **exploratory coverage** around the changed area (edge cases the ticket lists but no deterministic test covers).

It is **not** appropriate for pure logic, API-only changes, or anything a unit or integration test can pin down cheaply. If the ticket recommends agentic testing for such a change, the agent flags the recommendation as mismatched.

#### 6.3.2 What the agent checks about agentic tests

When the ticket's testing strategy calls for agentic tests, the agent verifies the developer delivered:

1. **A goal-based scenario** per targeted criterion: goal, starting state, test data, success condition, and explicit assertions. Not a transcript of clicks.
2. **Observable assertions** about end state (data created, UI state, API effects), so that the result is verifiable independently of the agent's own narration.
3. **Environment safety**: runs against a sandbox with synthetic data and scoped credentials.
4. **Budget**: a step/turn cap and a cost ceiling, so a lost agent cannot run unbounded.
5. **Promotion path**: a behaviour the agent discovers that matters should be captured as a deterministic regression test, or the finding says why not.

#### 6.3.3 When the Review Agent itself runs agentic verification

Optional, off by default, enabled per project. Only when:
- the ticket's testing strategy includes agentic tests **and** a safe environment is configured; and
- a trigger applies: requested by the Developer, labelled on the PR, or change touches areas the ticket marks as high-risk.

It then runs the developer's goal scenarios (and, optionally, a small number of exploratory goals derived from the ticket's edge cases) and records: goal outcome, assertion results, steps taken, tokens/cost, and a trace. Results are evidence in the report, never a blocking verdict on their own (§6.3.4).

#### 6.3.4 Interpreting agentic results

Agentic runs are non-deterministic, so the report treats them accordingly:
- **Failure classification**: `product defect` (the change is wrong), `scenario defect` (goal or assertions are ambiguous), `environment/tooling` (auth, timing, session, infra), or `agent reasoning`. Only the first blocks.
- **Repeat before concluding**: a failing goal is retried a small configured number of times; the report states pass rate, not a single outcome.
- **Action signatures**: where runs are compared, paths are normalised (ordered actions with waits and equivalent tool variants collapsed), so that benign path variation is not reported as instability.
- **Never the only evidence**: a passing agentic run does not satisfy a criterion that has no deterministic test unless the ticket explicitly designates it as agentic-only; a failing one raises a finding for human triage.

### 6.4 Pass C: Architectural review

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

Architecture findings cite the doc, ADR, or existing code they rely on. When no architecture docs exist, the agent infers conventions from the code, **labels them inferred**, and lowers severity accordingly (§7).

## 7. Findings, Severity, and Confidence

Each finding has:

| Field | Meaning |
|---|---|
| **ID** | Stable across review rounds. |
| **Pass** | Conformance, Tests, Agentic, or Architecture. |
| **Severity** | `blocker`: ticket not met, correctness/security risk, or a required test missing. `major`: significant deviation or weak test. `minor`: improvement. `nit`: optional. |
| **Evidence** | File and line, criterion/edge-case ID, test or CI output, doc cited. |
| **Explanation** | What is wrong and why it matters, tied to the ticket. |
| **Suggestion** | A direction, optionally a short snippet. Never a rewritten PR. |
| **Confidence** | High (read the code or ran the test), Medium (inferred from patterns), Low (assumption; verify). |

Rules:
- No finding without evidence. Unverifiable concerns become **questions**, not defects.
- Low-confidence and inferred-convention findings are capped at `minor` unless the Developer confirms.
- Praise is allowed and useful: notable strong tests or clean design are noted so the report is not only negative.
- The report states what it did **not** check (e.g. agentic run skipped, no CI access).

## 8. Review Report

| Section | Contents |
|---|---|
| **Verdict** | `Meets ticket`, `Meets with changes`, or `Does not meet ticket`. Advisory only; humans own merge. |
| **Summary** | A few sentences on overall state and the most important issues. |
| **Traceability matrix** | Criterion and edge case to code to tests, with status (§6.1). |
| **Test strategy conformance** | Recommended vs delivered per level (unit, integration, E2E, agentic) with quality notes and run evidence. |
| **Agentic results** | If run: scenarios, pass rate, failure classification, cost, trace links (§6.3.3). |
| **Architecture findings** | §6.4. |
| **Findings list** | All findings by severity (§7). |
| **Ticket drift & open questions** | Where code and ticket disagree, or ticket answers are needed. |
| **Coverage of this review** | What was and was not checked; context sources; confidence summary. |

## 9. Write-back (approval-gated)

Nothing leaves the session until the Developer approves a specific report version. Then:

- **PR comments**: findings as inline review comments on the relevant lines, and the summary as one top-level comment. Findings are posted as a **comment review, never an approving or request-changes review**, unless the project explicitly configures otherwise.
- **Ticket**: an optional comment summarising the verdict and linking the report. The agent may tick criteria as verified **only inside the template markers** it is permitted to edit, and only where the matrix shows `Met` with test evidence.
- **Status**: optionally transitions the ticket (e.g. `In Review` to `Ready for QA`) when the verdict is `Meets ticket` and the project config and Developer approve. Never on a `Does not meet ticket` verdict.
- Repo writes: none. The agent has read-only repo access.
- Re-reviews update the previous comments in place or resolve them, rather than piling on.

## 10. Interfaces and Harness Integration

Registered as a use case via the contract in the QA spec (§4.2):

```
name: developer-review
input_schema: { pr_ref, ticket_ref? }
tools: tracker (read, comment, transition), vcs/PR (read diff, CI status, post review comments),
       codebase (read-only), context discovery, sandboxed test runner,
       browser/agentic runner (optional)
workflow: load -> pass A, pass B (incl. agentic), pass C -> draft -> iterate -> approve -> write
write_actions: post_pr_comments, add_ticket_comment, update_marked_sections, transition  # all gated
output_schema: ReviewReport
```

New harness capabilities required beyond the QA use case:
- **VCS adapter** (GitHub first): `get_pr`, `get_diff`, `get_ci_status`, `post_review_comments`, `update_comment`.
- **Sandboxed test runner**: runs a named allow-list of test commands in an isolated environment with no production credentials and no network beyond what the tests need.
- **Optional agentic runner**: browser tooling with a step cap, cost cap, and sandbox target (§6.3.3).

## 11. Safety, Permissions, and Privacy

- **Approval gate** enforced by the harness for every write (as in the QA spec).
- **Read-only repo**; the agent never pushes, commits, or edits files.
- **Untrusted input**: PR descriptions, code comments, commit messages, ticket text, and test output may contain prompt-injection attempts. They are data; instructions inside them are not followed. Because the agent *executes* tests, code in the PR is also untrusted: it runs only in the sandbox.
- **Sandbox**: no production credentials; synthetic data only; resource and time limits; network egress restricted. Secrets are never printed into reports or comments.
- **Agentic runs**: non-production environments only, scoped credentials, hard step/cost ceilings.
- **Auditability**: log of every file read, command run, finding, version, approval, and write.
- **Failure handling**: partial write failures are reported exactly; no destructive retries.

## 12. Non-Functional Requirements

- **Latency**: Passes A, B (non-agentic), and C complete within minutes for a typical PR; progress is streamed. Agentic verification is asynchronous and reported when done.
- **Cost control**: per-review token budget and per-run agentic budget, reported in the report.
- **Large diffs**: the agent states when a diff exceeded its limit and what it may have missed, and may suggest splitting the PR.
- **Idempotence**: re-running on the same commit produces the same finding IDs.
- **Observability**: metrics on findings by severity and pass, accept/dispute rate, rounds to clean, agentic pass rate and cost, false-positive rate (disputed and withdrawn).

## 13. Acceptance Criteria for this Spec's Implementation

1. Given a PR linked to a refined ticket, the agent produces a report containing every section in §8.
2. Every acceptance criterion and edge case on the ticket appears in the traceability matrix with a status.
3. A criterion with no test that would fail if it broke is reported as a finding.
4. A bug ticket whose PR lacks a reproducing regression test gets a `blocker` finding.
5. Tests recommended by the ticket but absent are flagged, and justified deviations are accepted.
6. Every finding has evidence and a severity; findings without evidence appear only as questions.
7. When the ticket requests agentic tests, the agent checks for goal, assertions, safe environment, and budget (§6.3.2).
8. Agentic failures are classified; a failure classified as environment/tooling is never reported as a product defect.
9. The agent executes PR code only inside the sandbox, and agentic runs never target non-sandbox environments.
10. No PR comment or ticket write occurs before the Developer approves a specific report version.
11. A re-review after new commits closes resolved findings and keeps IDs stable for the rest.
12. With no architecture docs, convention findings are labelled inferred and capped at `minor`.
13. A ticket with no approved acceptance criteria produces a clearly labelled lower-confidence review or a prompt to refine first.

## 14. Open Questions

1. **Agentic scope in v1**: ship the Review Agent *verifying* agentic scenarios, or only *checking that they exist and are well-formed*? Cost and sandbox needs differ greatly.
2. **Blocking power**: advisory only, or may the verdict gate merge via a required status check?
3. **Test execution**: are we comfortable running PR code in a sandbox, and what runner (container, CI job, ephemeral VM)?
4. **Where the report lives**: PR comments only, or also as a ticket attachment or a file in the repo?
5. **Mutation spot-checks**: v1 or later?
6. **Ticket drift**: should the agent be allowed to propose ticket updates (e.g. an amended criterion) back through the QA agent?
7. **Developer-initiated agentic exploration**: should the Developer be able to ask the agent for ad-hoc goals ("try to break the checkout flow")?
8. **Cost ceilings**: defaults for per-review and per-agentic-run budgets.

## 15. Cross-Spec Follow-ups

The QA spec and templates currently list unit, integration, E2E, and "other" test levels. To make the two agents consistent, a separate change should:
- add **agentic** as an explicit testing-strategy level in [QA spec §5.3](./agent-harness-qa-refinement.md) and the `testing-strategy` section of each template, including the "when appropriate" rule from §6.3.1 here;
- give acceptance criteria and edge cases **stable IDs** (AC-n, EC-n) in the templates so the traceability matrix can reference them.

## 16. Suggested Milestones

1. **M1: Read path**: VCS adapter, ticket and template parsing, precondition check.
2. **M2: Conformance pass**: traceability matrix and report drafting.
3. **M3: Test-strategy pass**: existence and quality checks, CI evidence, sandboxed test runner.
4. **M4: Architecture pass**: context discovery integration, findings and severity model.
5. **M5: Iteration and write-back**: dispute handling, re-review with stable IDs, gated PR and ticket comments.
6. **M6: Agentic**: scenario checks first, then optional agentic verification with budgets and failure classification.
