# Research: QA frameworks and tools for the harness

| | |
|---|---|
| **Status** | Research only. Nothing here is installed or wired in. |
| **Date** | 12 December 2026 (versions and links checked that day) |
| **Goal it serves** | The [spec](../specs/agent-harness-qa-refinement.md): help with ticket refinement, edge cases, test scenarios and validating unit tests, for Vite / React codebases |

## Summary

No single framework covers the whole goal. Each part of it has a reputable option, and most of them plug into the parts the harness already has (skills, MCP servers, the `bash` tool, ticket templates):

| Part of the goal | Best fit | How it reaches the harness |
|---|---|---|
| Ticket refinement | **Example Mapping** (Cucumber) and **Gherkin `Rule` / `Example`** | A QA skill and a change to the story template |
| Edge cases | **Heuristic Test Strategy Model** (James Bach), **Test Heuristics Cheat Sheet** (Elisabeth Hendrickson), ISTQB test design techniques | A QA skill with a checklist the agent must work through |
| Test scenarios | **Microsoft PICT** (pairwise), **Playwright Test Agents** (planner) | A skill, plus the `bash` tool or an MCP server |
| Validating unit tests | **StrykerJS** (mutation testing), **fast-check** (property-based tests), **`@vitest/eslint-plugin`** (test smells) | The developer agent runs them with the `bash` tool after writing specs |
| Vite / React | **Vitest** (browser mode + `vitest-browser-react`), **Playwright**, **Storybook** (Vitest addon + MCP) | Docs through MCP; tests through `bash` |
| Up-to-date docs | **Context7 MCP** (stdio), or **`mcpdoc`** over the official `llms.txt` files | A new `harness/mcp/<name>.py` module |
| Checking the agents themselves | **promptfoo** or **Inspect AI** | Run against the harness in one-shot mode (`-p --json`) |

If we only do three things, the strongest return for the effort is:

1. **A mutation-testing step for the developer agent** (StrykerJS on the demo store). It is the only item here that checks whether a test would actually fail if the code broke, which is spec §9.5's main rule ("at least one assertion that **fails if it breaks**"). Today nothing checks that.
2. **An edge-case skill for the QA agent** built from the heuristics catalogues and the ISTQB techniques. It gives "Edge Cases & Risks" a repeatable checklist instead of whatever the model thinks of.
3. **A docs MCP server** (Context7, or `mcpdoc` with the Vite, Vitest, React and Playwright `llms.txt` files), so both agents read current docs for the versions the repo uses rather than relying on what the model remembers.

## What the project has today

Facts that decide what fits:

- **The harness is Python** (`anthropic`, `mcp`), tested with `pytest`. Integrations are MCP servers, one module per server in `harness/mcp/`. **The MCP client only speaks stdio** (`harness/mcp/base.py` uses `stdio_client`), so hosted HTTP servers need a stdio package or a bridge such as [`mcp-remote`](https://github.com/punkpeye/mcp-remote).
- **Skills** use the open [Agent Skills format](https://agentskills.io/specification), at most 1,000 words per skill body (`SKILLS_MAX_WORDS_SIZE`), with roles under `metadata.assigned_roles`.
- **Ticket templates** have marked agent sections: acceptance criteria, edge cases, testing strategy, related tickets, open questions.
- **The demo target** (`demo/stochastic-store`) is Vite 7.3 + vanilla JS (no React) + Express 5, tested with Vitest 3.2.7, Supertest, Playwright 1.65 and axe, with V8 coverage thresholds. It already has seeded randomness and one hand-written "total = sum of parts" property check.
- **Spec open question 16** asks for stable AC-n / EC-n numbering in the templates. Several items below depend on it.

Version note: some of the newer Vitest tooling needs **Vitest 4 or 5** (`vitest-browser-react` needs 4+, `@fast-check/vitest` 0.6 needs ^4.1 or ^5). The demo is on Vitest 3, so using those means upgrading it first.

---

## 1. Ticket refinement

### Example Mapping (Cucumber)

[Example Mapping](https://cucumber.io/docs/bdd/example-mapping/) is Matt Wynne's technique for the refinement conversation, published by the Cucumber team. A story is mapped into four kinds of card:

| Card | Meaning | Where it lands in our story template |
|---|---|---|
| Yellow: story | The ticket | Title and User Story |
| Blue: rule | An acceptance criterion | Acceptance Criteria (AC-n) |
| Green: example | A concrete case that shows the rule | Given/When/Then under each AC, and Edge Cases |
| Red: question | Something nobody can answer yet | Open Questions |

Why it fits: it is the same shape as spec §5.2, and it comes with two useful warning signs the QA agent could report. Many red cards mean the ticket is not ready. Many blue cards mean the story is too big and should be split (spec open question 7).

How to integrate: a `qa` skill (for example `example-mapping`) that tells the agent to draft the ticket as rules, then examples per rule, then questions, and to report the counts as a readiness signal. No dependency to install.

### Gherkin with `Rule` and `Example`

Gherkin's `Rule:` keyword (see [Gherkin Rules](https://cucumber.io/blog/bdd/gherkin-rules/)) is the written form of an example map: one `Rule` per acceptance criterion, `Example`s under it. Using it in the template's Acceptance Criteria section would make criteria precise and later executable:

- **Python:** [pytest-bdd](https://github.com/pytest-dev/pytest-bdd) (supports `Rule` since v8).
- **JS / Playwright:** [playwright-bdd](https://github.com/vitalets/playwright-bdd) (supports `Rule`; v9 also ships a `playwright-bdd` agent skill for writing feature files and step definitions).

Recommendation: use Gherkin as the **format** for acceptance criteria in tickets now. Adopting a BDD **runner** is a bigger decision for the target repo's team; the demo's existing Vitest and Playwright tests don't need it.

### Readiness checks

Two light, well-known checklists the QA agent can apply and report on:

- **INVEST** (Independent, Negotiable, Valuable, Estimable, Small, Testable) for whether the story is a good story.
- The **Specs/Designs Watchlist** in the [Test Heuristics Cheat Sheet](https://www.ministryoftesting.com/insights/test-heuristics-cheat-sheet): ambiguity, weasel words ("should", "may", "could"), and "fudge" ("resolved later"). Useful for flagging untestable wording in the author sections.

---

## 2. Edge cases

The harness's edge-case quality now depends on what the model thinks of. Published heuristics catalogues give it a checklist to work through, and they are the main sources testers use.

### Heuristic Test Strategy Model (James Bach)

[HTSM v6.3](https://www.satisfice.com/download/heuristic-test-strategy-model) organises test ideas by product element. The **SFDIPOT** mnemonic is the part most useful for edge cases: Structure, Function, Data, Interfaces, Platform, Operations, Time. It also has quality criteria (capability, reliability, usability, security, performance...) that line up with spec §5.2's risk list.

### Test Heuristics Cheat Sheet (Elisabeth Hendrickson)

From *Explore It!*, maintained by [Ministry of Testing](https://www.ministryoftesting.com/insights/test-heuristics-cheat-sheet). Concrete, short heuristics that a model can apply one by one:

- **Boundaries** and **Goldilocks** (too big, too small, just right)
- **Count**: 0, 1, many
- **CRUD**, **Follow the Data**, **Dependencies**
- **Interruptions**, **Starvation**, **Multi-user**, **Flood** (double submit)
- **State analysis** and **Sequences**
- **RCRCRC** (Karen N. Johnson) for regression: Recent, Core, Risky, Configuration-sensitive, Repaired, Chronic. This fits spec §5.3's "regression risk in nearby areas".

### ISTQB test design techniques

The standard black-box techniques: **equivalence partitioning**, **boundary value analysis**, **decision tables**, **state transition testing**. They turn a rule into a small, justified set of examples.

Worked example on our own demo ticket ([example-ticket-01](../../demo/tickets/example-ticket-01.md), free express over £150): boundary value analysis on integer pence gives £149.99, £150.00 and £150.01, and the ticket's own wording ("more than £150") makes £150.00 an open question. A decision table across standard/express, below/above each threshold, and with/without a `FREESHIP` code finds the interaction with the existing discount.

### How to integrate

One `qa` skill, for example `edge-case-heuristics`, under the 1,000-word limit:

1. For each AC, apply the ISTQB techniques that fit (boundaries for numbers and lengths, decision tables for combined conditions, state transitions for flows).
2. Walk SFDIPOT and the cheat-sheet list; for each heuristic, either add an EC or skip it silently.
3. Tag each EC with the heuristic that found it and its source (codebase, related ticket, inferred), as spec §5.2 already asks.

Tagging makes the output reviewable: a reviewer can see that "Count: 0 items" was considered.

---

## 3. Test scenarios

### Pairwise and combinatorial design

When a ticket has several independent options (delivery method × discount code × basket size × device), testing every combination is too many tests. Pairwise testing covers every pair of values with far fewer cases.

- [Microsoft PICT](https://github.com/microsoft/pict): command-line, plain-text models, constraints, reproducible seeds. The reference tool.
- [allpairspy](https://github.com/thombashi/allpairspy): Python library, MIT.

How to integrate: the QA agent writes a PICT model in the testing strategy and the case list it generates; the developer agent turns them into `test.for` / `it.each` tables. PICT would run through the `bash` tool (with approval), so no new integration is needed.

### Playwright Test Agents (planner, generator, healer)

[Playwright Test Agents](https://playwright.dev/docs/test-agents) (since Playwright 1.56; the demo has 1.65) are three agent definitions plus a test-aware MCP server (`npx playwright run-test-mcp-server`):

- **Planner** explores the running app and writes a Markdown test plan to `specs/`.
- **Generator** turns the plan into Playwright tests, checking selectors live.
- **Healer** runs failing tests and patches them.

Fit and risks:

- The **planner** is useful for the QA agent's end-to-end recommendations: it grounds scenarios in the real UI. Its output is a plan, which matches use case 1 (recommend, don't write).
- The **generator** would cover spec open question 10 (should the developer agent write end-to-end specs?).
- **Be careful with the healer.** Its own definition tells it to "do the most reasonable thing possible to pass the test" and to mark tests `test.fixme()` if stuck. That conflicts with spec §9.6: a failing spec must be classified, and product defects must not be "fixed" in the spec. If used at all, only behind approval and with assertion changes shown to the developer.
- These agents report nothing about which acceptance criteria are covered; the harness would still need its AC-n / EC-n mapping.

Integration: the MCP server is stdio, so it can be a `harness/mcp/playwright.py` module. It exposes about 90 tools, most of them browser actions, so it should be given to one persona only and filtered (`--deny`) to keep the tool list small.

---

## 4. Validating unit tests

This is the weakest area today. The developer agent runs the tests it writes, but a passing test can still assert nothing useful. Coverage (which the demo enforces at 95%) shows that code ran, not that a test would notice it breaking.

### Mutation testing: StrykerJS (JS) and mutmut (Python)

Mutation testing makes small changes to the code ("mutants": `>` to `>=`, `+` to `-`, a removed call) and runs the tests against each. A mutant that no test catches ("survived") is a test that would not notice that bug.

- [StrykerJS](https://stryker-mutator.io/docs/stryker-js/vitest-runner/) with `@stryker-mutator/vitest-runner`. Mature, Apache-2.0, HTML and JSON reports. **Use 10.1.1 or later**: earlier runners silently report every mutant as survived on Vitest 5. For the demo's API tests, set `vitest.related: false`, because Supertest tests reach the code through HTTP rather than importing it.
- [mutmut](https://mutmut.readthedocs.io/) 3.10 for the harness's own Python tests (pytest only, incremental, fast). [Cosmic Ray](https://cosmic-ray.readthedocs.io/) if a non-pytest runner is ever needed.

There is published evidence that this pairs well with LLM-written tests: Meta's [ACH system](https://arxiv.org/abs/2501.12862) (FSE 2025) generates mutants for a stated concern and then has an LLM write tests that kill them. Engineers accepted 73% of the tests. Its assurances (the test builds, passes reliably, and catches a fault no existing test catches) are a good definition of done for the developer agent.

How to integrate, smallest first:

1. **Report:** after writing specs, the developer agent runs Stryker on the changed source files only (`--mutate src/lib/pricing.js`) and reports surviving mutants next to the spec assertions.
2. **Gate:** an assertion tagged `[new]` must kill at least one mutant on the code it targets, or the agent says why not. This makes "fails if it breaks" checkable.
3. **Hardening loop** (ACH-style): survivors on AC-related lines become proposed `[new]` assertions in the next version, which the developer approves as usual.

Mutation runs are slow on a whole suite. Scope them to the diff, and use `--ignoreStatic` for quick runs.

### Property-based testing: fast-check and Hypothesis

Property tests generate many inputs and shrink failures to the smallest case. They find edge cases nobody listed.

- [fast-check](https://fast-check.dev/) with [`@fast-check/vitest`](https://www.npmjs.com/package/@fast-check/vitest) (`test.prop(...)`). Fits the demo well: money in integer pence, VAT, thresholds and discounts all have clear properties (totals are never negative; a total equals the sum of its parts; moving over a threshold never raises the price). The demo's hand-written random check is a property test without shrinking.
- fast-check publishes an Agent Skill, [`javascript-testing-expert`](https://github.com/dubzzz/fast-check/blob/main/skills/javascript-testing-expert/SKILL.md) (MIT), in the same format our skills use. It is about 2,400 words, so it needs trimming (or a higher `SKILLS_MAX_WORDS_SIZE`) and adding `metadata.assigned_roles: dev`. Some of its conventions (`.spec.ts` next to source, `it` over `test`) conflict with the demo's layout; our spec already says the repo's conventions win.
- [Hypothesis](https://hypothesis.readthedocs.io/) for the harness's Python code.

### Static checks for test smells

Cheap and immediate. They catch common problems in AI-written tests before running anything:

- [`@vitest/eslint-plugin`](https://www.npmjs.com/package/@vitest/eslint-plugin): `expect-expect` (a test with no assertion), `no-conditional-expect`, `no-conditional-in-test`, `no-identical-title`, `no-focused-tests`...
- [`eslint-plugin-playwright`](https://www.npmjs.com/package/eslint-plugin-playwright): the same ideas for end-to-end tests, plus `no-wait-for-timeout` and `no-force-option`. This covers spec §9.6's "no sleeps".
- [`eslint-plugin-testing-library`](https://github.com/testing-library/eslint-plugin-testing-library) for React component tests.

The demo already runs ESLint 9 with flat config, so this is a config change. The developer agent should run `npm run lint` on the files it wrote.

### Vitest's own guidance

Vitest's docs now have a page on [writing tests with AI](https://vitest.dev/guide/learn/writing-tests-with-ai). Its review checklist is worth copying into the developer persona: weak assertions like `toBeDefined()`, over-mocking, Jest APIs (`jest.fn`) in Vitest code, mocks not restored (`restoreMocks: true`), and always using `vitest run` so the agent isn't stuck in watch mode.

---

## 5. Vite and React

The demo store is not React, but target repos may be. The current, well-supported stack:

| Layer | Tool | Notes |
|---|---|---|
| Unit and component | [Vitest](https://vitest.dev/) | Vite-native. Vitest 5 is current; the demo is on 3. |
| Component in a real browser | [Vitest browser mode](https://vitest.dev/guide/browser/) + [`vitest-browser-react`](https://vitest.dev/api/browser/react) | Recommended over jsdom for React. Locators retry automatically, so fewer flaky tests. Needs Vitest 4+. |
| Component queries | [React Testing Library](https://testing-library.com/docs/react-testing-library/intro/) | Still fine in jsdom and widely known. Same "test like a user" principles. |
| Network mocking | [MSW](https://mswjs.io/) | Mocks at the network level; the same handlers work in Node, browser mode and Storybook. |
| End to end | [Playwright](https://playwright.dev/) | Already used by the demo. |
| Accessibility | [axe-core](https://github.com/dequelabs/axe-core) via `@axe-core/playwright` or the Storybook a11y addon | Already used by the demo. |
| Component catalogue | [Storybook](https://storybook.js.org/) with the [Vitest addon](https://storybook.js.org/docs/writing-tests/integrations/vitest-addon) | Stories become component tests in browser mode. |

### Storybook MCP

For React repos that already use Storybook, [`@storybook/addon-mcp`](https://storybook.js.org/docs/ai/reference/mcp-server) serves an MCP endpoint from the running Storybook. Useful tools for us: `docs-list` / `docs-show` (component props and usage), `stories-changed` (stories affected by uncommitted changes, which fits the developer agent's "local changes" input), and `test-run` (runs story tests with accessibility checks). Caveats: it is marked as a preview, it is HTTP only (needs `mcp-remote` for our client), and Storybook must be running.

### Vitest MCP

There is no shipped official Vitest MCP server yet. [`vitest-community/mcp`](https://github.com/vitest-community/mcp) is the official repository but is still in progress, and the Vitest maintainers have said that letting an agent run the `vitest run` CLI works well. Our `bash` tool already does that. The one real gap is getting **uncovered lines and branches** in a form an agent can act on; a JSON coverage report (`--coverage.reporter=json`) read by the agent covers it for now. Re-check this before building anything custom.

---

## 6. Up-to-date docs for the agents (MCP)

Models are trained on older versions, and most training data for test code is Jest. Vitest's own docs name "Jest APIs in Vitest tests" as the most common AI mistake. A docs source the agents can query fixes that.

### Official `llms.txt` files

Vite, Vitest and React all publish LLM-friendly indexes that link to Markdown versions of every page:

- Vite: <https://vite.dev/llms.txt> (and `llms-full.txt`)
- Vitest: <https://vitest.dev/llms.txt>
- React: <https://react.dev/llms.txt>
- Playwright and Storybook docs are also on Context7 (below).

### Option A: Context7 MCP

[Context7](https://context7.com/) (Upstash) indexes library docs and serves them over MCP with two tools: `resolve-library-id` and `query-docs` (which takes a `version`, so answers match the repo's lockfile). Library IDs: Vite `/vitejs/vite`, Vitest `/vitest-dev/vitest`, React `/reactjs/react.dev`, Playwright `/microsoft/playwright`.

- **Stdio package exists:** `npx -y @upstash/context7-mcp` with `CONTEXT7_API_KEY`. That fits our client as is.
- It's a third-party hosted index. Queries leave the machine (fine for public docs, but don't send ticket text in queries).
- Both tools are read-only, so they run without approval in our harness.

### Option B: `mcpdoc` over `llms.txt`

[`mcpdoc`](https://github.com/langchain-ai/mcpdoc) (LangChain, MIT) is a small stdio MCP server, launched with `uvx`, that serves a list of `llms.txt` files you choose and fetches pages only from those domains. It uses the official docs directly, with no third-party index and no API key, and the trace shows exactly which page was read.

### Recommendation

Start with **`mcpdoc`** on the Vite, Vitest, React and Playwright `llms.txt` files. It fits the project's existing pattern (Python, `uvx`, stdio, no secret) and is auditable. Add Context7 if version-specific answers or wider library coverage turn out to matter. Either one is a single new module in `harness/mcp/`, shaped like `jira.py`. Spec §6.3 should then say that the agent checks framework APIs against these docs before recommending test code.

### Related: the Jira server

Not a QA framework, but found during this research: for Jira Cloud, Atlassian now runs an official [Rovo MCP server](https://developer.atlassian.com/cloud/rovo-mcp/) (`https://mcp.atlassian.com/v2/mcp`, OAuth 2.1 or API token, HTTP only). The harness uses the community `mcp-atlassian`, which is still the option for Jira Server / Data Center. It has had many security advisories in 2026 ([summary](https://hostedmcp.org/mcp/jira)), so pin a recent version (0.24.2 or later).

---

## 7. Checking the agents themselves

To know whether the QA and developer agents are improving, their outputs need tests too. Spec §11 already lists metrics (approval rate, dispute rate, false positives). Two reputable open-source eval frameworks fit:

| | [promptfoo](https://www.promptfoo.dev/) | [Inspect AI](https://inspect.aisi.org.uk/) |
|---|---|---|
| By | Promptfoo (now part of OpenAI), MIT | UK AI Security Institute + Meridian Labs, MIT |
| Evals written in | YAML | Python |
| Good at | CI gates; checks on which tools were called and in what order; red teaming (prompt injection through ticket text, spec §10) | Agents acting in sandboxes; repeated runs with error bars |
| Fit here | Run `qa_harness qa -p ... --json` on the `demo/tickets/` set and assert on sections, AC→test mapping and refused writes | Heavier; worth it only if we benchmark the developer agent writing and running specs in a container |

`demo/tickets/README.md` already keeps expected answers out of the repo so the agent can't read them. An eval suite is where those expected answers would live.

Suggested checks for the QA agent: every template section present; every AC maps to at least one test (spec §12, use case 1 item 2); known edge cases found (for example the £150.00 boundary and the interaction with the `FREESHIP` code); no tracker write without approval. For the developer agent: every `[new]` spec kills a mutant (section 4); no production file changed.

**Pick promptfoo first**: it's lighter and its CI gate matches how the demo already runs QA.

---

## Considered and not recommended (for now)

- **Self-healing end-to-end tools** (Playwright's healer and commercial equivalents) used without review. They can turn a real regression into a passing test, which goes against spec §9.6.
- **Commercial AI test generators** (hosted "AI QA" platforms). They overlap with what the harness is, add a vendor, and are harder to audit than open tools driven by our own personas.
- **A full BDD runner in the demo.** Gherkin as the ticket format is worth it; Cucumber-style step definitions on top of good Vitest and Playwright tests mostly add upkeep.
- **Unofficial Vitest MCP servers.** The `bash` tool already runs Vitest; wait for the official server.

## Suggested order

| # | Change | Persona | Effort | Depends on |
|---|---|---|---|---|
| 1 | Stable AC-n / EC-n numbering in ticket templates (spec open question 16) | both | S | |
| 2 | `edge-case-heuristics` skill (HTSM / cheat sheet / ISTQB techniques) | qa | S | |
| 3 | `example-mapping` skill and Gherkin `Rule` format in the story template | qa | S | 1 |
| 4 | Docs MCP module (`mcpdoc`, later Context7) | both | S | |
| 5 | `@vitest/eslint-plugin` + `eslint-plugin-playwright` in the demo | dev | S | |
| 6 | StrykerJS in the demo; developer agent reports surviving mutants on changed files | dev | M | |
| 7 | Upgrade demo to Vitest 4/5; add `@fast-check/vitest`; trimmed fast-check skill | dev | M | |
| 8 | promptfoo eval suite over `demo/tickets/` | harness | M | 1 |
| 9 | Pairwise (PICT) in the testing strategy for multi-option tickets | qa, dev | S | 2 |
| 10 | Playwright planner via MCP for end-to-end recommendations | qa | M | |
| 11 | Storybook MCP for React target repos | dev | M | an HTTP bridge or HTTP transport in `harness/mcp/base.py` |

Effort: S = a skill, a config change or one module; M = new tooling plus persona changes.

## Sources

- Harness spec: [`docs/specs/agent-harness-qa-refinement.md`](../specs/agent-harness-qa-refinement.md)
- Example Mapping: <https://cucumber.io/docs/bdd/example-mapping/>, <https://cucumber.io/blog/bdd/example-mapping-introduction/>
- Gherkin Rules: <https://cucumber.io/blog/bdd/gherkin-rules/>; pytest-bdd: <https://github.com/pytest-dev/pytest-bdd>; playwright-bdd: <https://github.com/vitalets/playwright-bdd>
- Heuristic Test Strategy Model: <https://www.satisfice.com/download/heuristic-test-strategy-model>
- Test Heuristics Cheat Sheet: <https://www.ministryoftesting.com/insights/test-heuristics-cheat-sheet>
- PICT: <https://github.com/microsoft/pict>; allpairspy: <https://github.com/thombashi/allpairspy>
- Playwright Test Agents: <https://playwright.dev/docs/test-agents>
- StrykerJS Vitest runner: <https://stryker-mutator.io/docs/stryker-js/vitest-runner/>; Vitest 5 runner bug and fix: <https://tim-schipper.nl/en/blog/stryker-vitest-5-all-mutants-survive>
- mutmut: <https://mutmut.readthedocs.io/>; Cosmic Ray: <https://cosmic-ray.readthedocs.io/>
- Meta ACH, mutation-guided LLM test generation: <https://arxiv.org/abs/2501.12862>
- fast-check with Vitest: <https://fast-check.dev/docs/tutorials/setting-up-your-test-environment/property-based-testing-with-vitest/>; fast-check agent skill: <https://github.com/dubzzz/fast-check/tree/main/skills/javascript-testing-expert>
- `@vitest/eslint-plugin`: <https://www.npmjs.com/package/@vitest/eslint-plugin>; `eslint-plugin-playwright`: <https://www.npmjs.com/package/eslint-plugin-playwright>
- Vitest, writing tests with AI: <https://vitest.dev/guide/learn/writing-tests-with-ai>
- `vitest-browser-react`: <https://vitest.dev/api/browser/react>
- Vitest MCP status: <https://github.com/vitest-dev/vitest/issues/8411>, <https://github.com/vitest-community/mcp>
- Storybook MCP: <https://storybook.js.org/docs/ai/reference/mcp-server>; Storybook Vitest addon: <https://storybook.js.org/docs/writing-tests/integrations/vitest-addon>
- `llms.txt`: <https://vite.dev/llms.txt>, <https://vitest.dev/llms.txt>, <https://react.dev/llms.txt>
- Context7 MCP: <https://context7.com/docs/resources/all-clients>, <https://github.com/upstash/context7/blob/master/packages/mcp/README.md>
- mcpdoc: <https://github.com/langchain-ai/mcpdoc>; mcp-remote: <https://github.com/punkpeye/mcp-remote>
- Atlassian Rovo MCP: <https://developer.atlassian.com/cloud/rovo-mcp/>; comparison with mcp-atlassian: <https://hostedmcp.org/mcp/jira>
- Eval frameworks compared: <https://agnostai.network/blog/inspect-ai-vs-deepeval-vs-promptfoo/>
