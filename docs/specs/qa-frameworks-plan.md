# Plan: adding the QA frameworks to the harness

| | |
|---|---|
| **Status** | Delivered in STOS-19, 12 December 2026 (see "Changes during delivery"). |
| **Based on** | [Research: QA frameworks and tools](../research/qa-frameworks.md) |
| **Scope** | Ticket refinement, edge cases, test scenarios (pairwise), validating unit tests, React demo, Context7, a disk cache for every adapter, promptfoo |

## Approach

Each area gets the smallest thing that works: a skill and reference material where instructions are enough, and an **adapter** only where the harness has to run code. An adapter is a small Python protocol with one **default implementation**, so a later tool (another docs service, another mutation tester) is a new class, not a rewrite.

| # | Area | Adapter (only where code is needed) | Default implementation | Skills |
|---|---|---|---|---|
| 1 | Ticket refinement | `ReferenceSource` | `LocalReferences` over `docs/reference/` | `example-mapping`, `gherkin-acceptance-criteria`, `story-readiness` |
| 2 | Edge cases | `ReferenceSource` (same) | same | `test-design-techniques`, `edge-case-heuristics`, `regression-risk` |
| 3 | Test scenarios | `PairwiseGenerator` | `PictGenerator` (`pypict`) | `pairwise-scenarios` |
| 4 | Validating unit tests | `MutationRunner` | `StrykerRunner` (JS) | `mutation-testing`, `property-based-testing`, `test-smells` |
| 5 | React demo | none | n/a | none |
| 6 | Up-to-date docs | `DependencyWatcher` (cache: see below) | `ManifestDiff` + `McpServerDiff`; Context7 MCP module | `docs-lookup` |
| all | Caching | `Cache`, applied by the adapter factory | `DiskCache` | none |
| 7 | Agent evals | `EvalTarget` | `evals/provider.py` running `qa_harness -p --json` | none |

Adapters live in `harness/adapters/` (one module per area). Each one is chosen by an env var that defaults to the default implementation, the same way `JIRA_MCP_COMMAND` overrides the Jira launch command.

### Caching, for every adapter

Every adapter goes through **one factory**, `harness/adapters/__init__.py: get(area)`. It picks the implementation, then wraps it in the cache when that area's policy allows. So any implementation added later is cached without extra code. It only has to give a `name` and `version`; both go into every key, so switching or upgrading an implementation never returns the old one's results.

```python
class Cache(Protocol):                         # default: DiskCache
    def get(self, namespace: str, key: str) -> dict | None
    def put(self, namespace: str, key: str, value: dict, ttl_days: int | None) -> None   # None = until the inputs change

def get(area):                                 # e.g. get("pairwise")
    impl = IMPLEMENTATIONS[area][os.environ.get(ENV[area], DEFAULT[area])]()
    policy = POLICIES[area]
    return CachedAdapter(impl, cache, policy) if policy and cache_enabled() else impl
```

- **One store**, `DiskCache`: JSON files under `$QA_HARNESS_CACHE_DIR`, else `$XDG_CACHE_HOME/qa_harness/cache/<namespace>/<key>.json`. Each file holds the result plus what produced it (implementation, version, inputs, stored, expires), so it's readable and safe to delete by hand.
- **Two kinds of key.** For **local, deterministic work** (pairwise, mutation runs) the key is a hash of the input **contents**; the entry never expires and a change to any input makes a new key. For **remote lookups** (docs) the key is a hash of the request, and the entry expires after a set time.
- **Two entry points, same store.** Adapters the harness calls go through `CachedAdapter`. MCP tools the **model** calls directly (Context7) go through `CachedTools`, a wrapper on the tool dispatcher (section 6). Either way the cache is checked before any work is done; the agent doesn't have to remember to look.
- **Never cached:** anything with side effects (tracker writes), anything that must be fresh (Jira reads, evals), errors.

| Adapter | Cached | Key (all also include implementation name + version) | Expires |
|---|---|---|---|
| `ReferenceSource` | only remote implementations; `LocalReferences` reads files that are already on disk | URL + ETag | 30 days |
| `PairwiseGenerator` | yes | model text, seed, strength | when the inputs change |
| `MutationRunner` | yes; the biggest saving (a run takes minutes) | contents of the mutated files, all test files, Stryker config, lockfile | when the inputs change |
| Docs (Context7 MCP tools) | yes | tool name + arguments (query, library, `version`) | `resolve-library-id` 30 days, `query-docs` 7 days |
| `DependencyWatcher` | no: its "already seen" list is **state** (`$XDG_STATE_HOME`), not cache. Clearing the cache must not re-announce everything. | | |
| `EvalTarget` | no: an eval must run the harness fresh. Run with `promptfoo eval --no-cache` for the harness provider. | | |

---

## 1. Ticket refinement

**Is there an MCP for it?** No suitable one. The closest are `gherkin-mcp` (a Gherkin parser and linter, not refinement guidance), the Cucumber Studio MCP (needs the paid product) and `qai-consultant-mcp` (its own summaries of testing standards). Each MCP server also adds its tool definitions to every request. Skills plus local reference files cost nothing until the agent loads them, so we use those.

### Reference material, stored in the repo

The project is educational, so we store full copies, each with its source and licence recorded.

```
docs/reference/
  sources.yaml                  # one entry per document: id, url, licence, retrieved, original, files
  example-mapping/              # cucumber/website docs (MIT), Markdown as published
  gherkin/                      # Gherkin reference incl. Rule / Example (MIT)
  invest/                       # Bill Wake, "INVEST in Good Stories" (2003), HTML converted to Markdown
  test-heuristics-cheat-sheet/  # Hendrickson / Quality Tree; PDF + Markdown transcription
  _originals/                   # PDFs and HTML exactly as downloaded
```

- **One topic per file, split by heading** (for example `test-heuristics-cheat-sheet/specs-watchlist.md`), so the agent loads a page, not a whole PDF.
- **`scripts/fetch_references.py`** re-downloads everything in `sources.yaml`, converts PDF and HTML to Markdown, and records a checksum. Running it again shows whether a source changed (`git diff`).
- `sources.yaml` keeps the licence for each document. The Cucumber docs are MIT. INVEST, the cheat sheet, HTSM, ISTQB and RCRCRC are all-rights-reserved or allow non-commercial extracts only. That is fine for this project, but it must be revisited if the repo is ever used commercially.

### Adapter: `ReferenceSource` and a `load_reference` tool

Skills name their references the same way they name templates today:

```yaml
metadata:
  assigned_roles: qa
  references: example-mapping, gherkin/rules   # docs/reference/<id>[/<file>]
```

```python
class ReferenceSource(Protocol):
    def list(self, ids) -> list[str]           # e.g. ["gherkin/rules", "gherkin/keywords"]
    def read(self, name) -> str                # one file's Markdown
```

- **Default:** `LocalReferences(root=docs/reference)`.
- **`load_reference`** is a read-only tool in `harness/skills/tools.py`, next to `load_skill` and `load_template`. It only accepts names the agent's loaded skills declare. `load_skill` output lists the references the skill declares.
- The validator checks that every declared reference exists, as it does for `template`.

### Skills (QA persona), each under 1,000 words

| Skill | Does | References |
|---|---|---|
| `example-mapping` | Draft the ticket as rules (AC), examples per rule, questions. Report the counts: many questions means not ready, many rules means split the story. | `example-mapping` |
| `gherkin-acceptance-criteria` | Write each AC as a Gherkin `Rule` with `Example`s, numbered AC-n (spec open question 16). | `gherkin` |
| `story-readiness` | INVEST check plus the cheat sheet's Specs/Designs Watchlist (ambiguity, weasel words, "fudge"). Output: one line per failed check. | `invest`, `test-heuristics-cheat-sheet/specs-watchlist` |

---

## 2. Edge cases

Same pattern as section 1: stored documents, the same `ReferenceSource`, no new adapter.

```
docs/reference/
  htsm/                         # James Bach, HTSM v6.3 (PDF + Markdown, split: SFDIPOT, quality criteria...)
  istqb-ctfl/                   # CTFL syllabus v4.0.1, chapter 4 (test techniques) + glossary entries used
  rcrcrc/                       # Karen N. Johnson, regression heuristic (TechTarget article + 2012 slides)
  data/
    blns.txt                    # Big List of Naughty Strings (MIT)
    falsehoods.md               # awesome-falsehood index (CC0): names, time, money, addresses...
    owasp-wstg-input-validation/  # OWASP WSTG input validation chapter (CC BY-SA 4.0)
```

| Skill | Does | References |
|---|---|---|
| `test-design-techniques` | For each AC: equivalence partitions, boundary values, decision table or state transitions, whichever fits. Each EC says which technique found it. | `istqb-ctfl/*` |
| `edge-case-heuristics` | Walk SFDIPOT and the cheat-sheet heuristics (Goldilocks, 0/1/many, CRUD, interruptions, flood...). Add an EC or skip silently. Tag each EC with heuristic and source. Use the data lists for input fields. | `htsm/sfdipot`, `test-heuristics-cheat-sheet/*`, `data/*` |
| `regression-risk` | RCRCRC over the code the ticket touches, for spec §5.3 "regression risk in nearby areas". | `rcrcrc` |

If `edge-case-heuristics` doesn't fit in 1,000 words, split the data-driven part into an `input-data-heuristics` skill rather than raising the limit.

---

## 3. Test scenarios: pairwise with PICT, run by Playwright and Vitest

Decided 12 December: **the harness generates the rows, and the QA agent puts the table in the ticket.**

**PICT decides *which* combinations to test; Playwright (or Vitest) *runs* each one.** They never talk to each other. The link is the table in the ticket, then a committed case file.

```
QA agent             writes a PICT model, calls generate_pairwise, and puts the model, the seed
                     and the table (with proposed expected results) in the ticket's Testing Strategy
reviewer             corrects expected results and answers the questions the agent raised
developer agent      copies the model and table into tests/cases/<ticket>-<feature>.pict / .json
                     and writes one parametrised test that loops over the rows
Playwright / Vitest  registers one test per row and runs it
```

### In the ticket (QA agent)

A new optional **Combinations** subsection under Testing Strategy in the story and bug templates, inside the agent markers:

````markdown
### Combinations (pairwise, PICT, seed 0)

```pict
Delivery: standard, express
Basket:   under75, 75to150, exactly150, over150
Code:     none, SHENANIGANS10, FREESHIP

IF [Code] = "FREESHIP" THEN [Delivery] = "standard";
```

| # | Delivery | Basket | Code | Expected | From |
|---|---|---|---|---|---|
| 1 | express | exactly150 | none | ? | Q-2: is £150.00 "more than £150"? |
| 2 | standard | over150 | FREESHIP | free standard shipping | AC-3 |
| … | | | | | |
````

The model is illustrative. All combinations would be 2 × 4 × 3 = 24 rows; pairwise gives about 12. The saving grows quickly: 6 options with 4 values each is 4,096 combinations against about 25 pairwise.

- **Factors come from the ACs**, one per independent input. Values come from the `test-design-techniques` partitions and boundaries (section 2), so pairwise builds on that skill rather than replacing it.
- **Expected results are proposed, not computed.** For each row the agent states the outcome and the AC it comes from. If no AC decides the row, it writes `?` and adds an open question. Those rows show exactly where the ticket is ambiguous, which is a refinement result in its own right.
- **Only when it pays.** Use pairwise when a rule has three or more independent factors. For two factors, a decision table (section 2) is clearer.
- **Browsers and devices stay Playwright projects**, not PICT factors. Playwright already runs every test once per project (the demo has a mobile project).

### In the target repo (developer agent)

```
tests/cases/stos-12-checkout.pict    # the model, copied from the ticket
tests/cases/stos-12-checkout.json    # rows + reviewed expected results
```

```json
{
  "model_sha256": "9c1f…",
  "seed": 0,
  "cases": [
    { "Delivery": "standard", "Basket": "over150", "Code": "FREESHIP", "expectedTotal": "…", "ac": "AC-3" }
  ]
}
```

```js
// tests/e2e/checkout-pairwise.spec.js
import { test, expect } from './fixtures.js';
import cases from '../cases/stos-12-checkout.json' with { type: 'json' };

for (const c of cases.cases.filter((c) => c.e2e)) {
  test(`checkout: ${c.Delivery}, ${c.Basket}, ${c.Code} (${c.ac})`, async ({ page }) => {
    // fill the basket for c.Basket, choose c.Delivery, apply c.Code
    await expect(page.getByTestId('order-total')).toHaveText(c.expectedTotal);
  });
}
```

- **Most rows run at the cheapest level.** Pricing combinations belong in Vitest (`test.for(cases.cases)` against the pricing module or the API). A few rows marked `"e2e": true` show the UI wiring in Playwright. The same file feeds both.
- **Rows still marked `?` are not turned into tests.** The developer agent reports them as blocked by the open question.
- **The developer agent regenerates before copying.** It runs `generate_pairwise` with the same model and seed and checks the rows match the ticket, so a hand-edited table is caught.
- **Drift check:** a small test helper hashes the `.pict` file and fails if it doesn't match `model_sha256`. CI needs no PICT install.
- Each test title carries its AC, so the AC-to-test mapping (spec §12) stays visible.

### Adapter

```python
class PairwiseGenerator(Protocol):
    def generate(self, model: str, seed: int = 0, strength: int = 2) -> list[dict[str, str]]
```

- **Default `PictGenerator`:** [`pypict`](https://pypi.org/project/pypict/) (Linux wheels include PICT), so no system install.
- Exposed as a read-only `generate_pairwise` tool for both personas. It returns the rows as a Markdown table ready for the ticket. Cached by model, seed and strength (see "Caching, for every adapter").
- allpairspy has had no release since 2023, so it isn't the default. `covertable` could be a second implementation behind the same protocol.
- **Rejected:** generating rows in the target repo at test time (`covertable` in the spec). It leaves nowhere to write reviewed expected results per row, and the rows never appear in the ticket or a diff.

### Skill (QA persona): `pairwise-scenarios`

When to use pairwise (three or more independent factors), how to write the model from the ACs and partitions, the PICT constraint syntax, calling `generate_pairwise`, and filling the Combinations table with expected results and their sources. References: `docs/reference/pict/` (the PICT user guide, MIT).

---

## 4. Validating unit tests

Needs Vitest 4.1 or later for `@fast-check/vitest`, so it comes after section 5's upgrade.

### Demo store (JS)

| Tool | Version | Change |
|---|---|---|
| StrykerJS | `@stryker-mutator/core` + `vitest-runner` 10.1.1 | `stryker.config.json`: node projects only (browser mode works since runner v9 but is slow), `vitest.related: false` for the Supertest tests, JSON reporter. `npm run mutate`. |
| fast-check | `fast-check` 4.11, `@fast-check/vitest` 0.6.2 | Replace the hand-written random check in `tests/unit` with `test.prop`. Add properties: total never negative, total = sum of parts, crossing a threshold never raises the price. |
| `@vitest/eslint-plugin` | 1.6.28 | `expect-expect`, `no-conditional-expect`, `no-conditional-in-test`, `no-identical-title`, `no-focused-tests` |
| `eslint-plugin-playwright` | 2.12.2 | e2e files: `no-wait-for-timeout`, `no-force-option` (spec §9.6 "no sleeps") |
| `eslint-plugin-testing-library` | 7.16.3 | component test files (section 5) |

### Harness (Python)

| Tool | Change |
|---|---|
| Hypothesis 6.173 | Dev dependency. Property tests where inputs vary: skill header parsing, `parse_list`, name rules, the cache key (section 6). Needs Python 3.11+, so `requires-python` goes from `>=3.10` to `>=3.11` (decided 12 December). |
| Ruff with the `PT` rules | The maintained Python counterpart of the smell plugins (ported from `flake8-pytest-style`). `pytest-smell` is stale. Dev dependency plus `[tool.ruff.lint] select = ["PT"]`, widened later. |

### Adapter: `MutationRunner`

Raw Stryker JSON is large. The agent needs only the surviving mutants on the lines it cares about.

```python
class MutationRunner(Protocol):
    def run(self, repo: Path, files: list[str]) -> MutationReport   # survivors: file, line, mutator, replacement
```

- **Default `StrykerRunner`:** runs `npx stryker run --mutate <files> --reporters json` through the existing shell runner (same approval rules as `bash`), then reduces `reports/mutation/mutation.json` to survivors.
- Exposed as a `mutation_report` tool for the dev persona. A Python implementation (`MutmutRunner`) can be added later behind the same protocol.

### Skills (dev persona)

| Skill | Does |
|---|---|
| `mutation-testing` | After writing specs, run `mutation_report` on the changed source files. Every `[new]` assertion must kill a mutant, or the agent says why not. Survivors on AC lines become proposed assertions. |
| `property-based-testing` | Trimmed from fast-check's `javascript-testing-expert` skill (MIT, stored in `docs/reference/fast-check-skill/`), plus Hypothesis for Python. The repo's conventions win. |
| `test-smells` | Vitest's "writing tests with AI" checklist (weak assertions, over-mocking, `jest.fn`, unrestored mocks, `vitest run` only). Run `npm run lint` on files written. |

---

## 5. Convert the demo to React

Goal: a React client that still calls the Express server, with unit, component (in the browser), end-to-end and accessibility tests. **Out of scope:** Storybook, MSW and anything else not listed.

| Package | Version | Note |
|---|---|---|
| `react`, `react-dom` | 19.3.1 | |
| `@vitejs/plugin-react` | **5.2.0** | 6.x needs Vite 8; the demo stays on Vite 7.3 |
| `vitest`, `@vitest/browser`, `@vitest/browser-playwright`, `@vitest/coverage-v8` | 5.1.2, all the same version | Vitest 5 needs Node 22.12+ (we have 22.23) |
| `vitest-browser-react` | 2.3.0 | renders components in browser mode |
| `@playwright/test` | 1.66.0 | e2e unchanged |

Steps:

1. **Client:** `client/js/*.js` becomes `client/src/` components (`App`, `Header`, `CollectionPage`, `ProductCard`, `CartDrawer`, `Checkout`). `api.js` stays a plain module (the only place that calls `/api`). The current hash routes, `data-testid`s, labels and roles are kept as they are.
2. **Acceptance for the conversion: the existing Playwright and axe specs pass unchanged**, and the API tests are untouched. That proves the rewrite kept the behaviour.
3. **Vitest projects** in one config:
   - `unit` and `api`: Node, as today.
   - `component`: browser mode, Chromium only (needed for V8 coverage in the browser), `tests/component/**/*.test.jsx`, `vitest-browser-react`.
   - Component tests stub the API with `vi.mock('../src/api.js')`. Their job is rendering and interaction. The end-to-end tests cover the real server.
4. **Coverage:** keep the 95/95/90/95 thresholds on `src/` (server). The client gets its own thresholds, set after the first measured run.
5. **Scripts:** `test:component`, and `qa` becomes lint, then coverage (all Vitest projects), then e2e.
6. Update the demo README and the research doc's "What the project has today".

---

## 6. Context7 docs, with a shared disk cache

### Context7 module

- **`harness/mcp/context7.py`**, shaped like `jira.py`: `npx -y @upstash/context7-mcp` over stdio, enabled when `CONTEXT7_API_KEY` is set (`CONTEXT7_MCP_COMMAND` overrides the command).
- Tools: `resolve-library-id` and `query-docs` (takes a `version`), both read-only, so they run without approval.
- **Free account:** 1,000 calls a month, then 20 a day. That makes the cache below worth having.
- Jira is indexed too, which helps the developer persona. For example `/websites/developer_atlassian_cloud_jira_platform_rest_v3` (Jira Cloud REST v3) and `/websites/atlassian_jira-software`.
- **Never send ticket text** in a query: queries leave the machine. The `docs-lookup` skill says so, and says to query by library, version and API name.

### `CachedTools`: the cache for MCP tools the model calls

Same `Cache` store as the adapters (see "Caching, for every adapter"), entered at the tool dispatcher:

```
Agent._run_tools --> CachedTools(CombinedTools(...), cache, policy)
                       hit:  return the stored result (no MCP call)
                       miss: call the tool, store the result if it wasn't an error
```

- **Key:** SHA-256 of the tool name plus the arguments as canonical JSON (sorted keys). The query text and `version` are part of the arguments, so a new library version is a new entry.
- **Policy, opt-in by tool:** only read-only tools that are pure lookups (the Context7 row in the cache table). An MCP module can declare its cacheable tools and their expiry on its `MCPServer` (new optional `cache` field), so a future docs server is cached by adding one line.
- **Both personas share the cache.** It is keyed by call, not by persona.
- **Phase 2, if exact-match hits are rare:** a read-only `search_docs_cache(library_id, words)` tool that lists earlier queries for a library, so the agent can reuse a near-duplicate answer.

### Reusing local tracing

The trace (`harness/trace.py`) already records every `tool_call` with its name, arguments, result and timestamp. But it is an append-only log per session, deleted after 30 days, with no lookup by call. So it cannot serve as the cache itself. What we share:

- **`harness/paths.py`:** one place for the state, log and cache directories. Today `trace.py` and `mcp/base.py` each repeat the XDG logic.
- **The trace records cache use:** `tool_call` gains `cached: true/false`, so a trace shows what the cache saved.
- **Seed the cache from traces:** `python -m harness.cache seed` reads the existing traces and stores the successful calls the policy allows, using each event's `ts` for expiry. Docs looked up in earlier sessions become cache hits on the first run.
- One cleanup at start-up for both: traces by `QA_HARNESS_TRACE_RETENTION_DAYS`, cache entries by their `expires`.

### Adapter: `DependencyWatcher` (run Context7 when new integrations appear)

"New integrations" means both new **packages** and new **MCP servers**.

```python
class DependencyWatcher(Protocol):
    def new_integrations(self, repo: Path, base: str) -> list[Integration]
        # Integration: kind ("package" | "mcp"), name, version, docs hints (library names or Context7 IDs)
```

The default runs two checks and merges their results:

- **`ManifestDiff` (packages):** compares `package.json` and `pyproject.toml` in the working tree with the same files at the base branch (`git show <base>:package.json`). Anything added, or bumped a major version, counts as new.
- **`McpServerDiff` (MCP servers):** two sources.
  - **The harness's own servers.** It compares what `harness.mcp.discover()` returns with the "already seen" list in the state dir, by server name and launch command. The comparison is at runtime, not against git, because a server can appear without a code change: setting `CONTEXT7_API_KEY` switches one on.
  - **The target repo's MCP configs** (`.mcp.json`, `.cursor/mcp.json`, `.vscode/mcp.json`), compared with the base branch like the manifests.
- **What to look up for a new MCP server:**
  - **Its package**, read from the launch command: `uvx mcp-atlassian` is the PyPI package `mcp-atlassian`, and `npx -y @upstash/context7-mcp` is the npm package.
  - **The service it wraps.** This comes from a new optional `docs` field on `MCPServer`; for example `jira.py` lists `/websites/developer_atlassian_cloud_jira_platform_rest_v3`.
- **When it runs:** when a persona starts or is selected with `/use`. New packages are reported to the dev persona only. New MCP servers are reported to both personas, because both get the tools. The first prompt gets a short note, for example: *"New since `main`: package `zod@4.2`; MCP server `context7` (`@upstash/context7-mcp`). Look up their docs with `docs-lookup` before using them."* After the note, the items are added to the "already seen" list.
- **Optional pre-warm** (`QA_HARNESS_DOCS_PREWARM=1`): resolve the library IDs straight away, through the cache. This spends free-tier calls, so it is off by default.

### Skill (both personas): `docs-lookup`

Check framework APIs against the docs for the repo's own versions (read from the lockfile) before recommending or writing test code. Resolve once, then query by API name. Don't put ticket content in queries.

---

## 7. Agent evals with promptfoo

**Account or not?** Not needed. `promptfoo eval` runs locally and is free (MIT, still open source after the OpenAI acquisition). An account is only for cloud sharing, hosted red-team generation and the dashboard. **Model calls still cost money**: the harness under test uses `ANTHROPIC_API_KEY`, and so do LLM-graded checks.

- **`evals/`** at the repo root: `package.json` pinning `promptfoo` 0.127.0 (Node 22.22.2+ or 24), `promptfooconfig.yaml`, test cases, and the expected answers that `demo/tickets/README.md` keeps away from the agent.
- **Adapter `EvalTarget`, default `evals/provider.py`:** a promptfoo Python provider that runs `uv run qa_harness <persona> -p "<prompt>" --json` and returns the reply and the tool calls. Assertions can then check the sections, the AC-to-test mapping and refused writes.
- First checks, on `demo/tickets/`: every template section present; every AC maps to a test; the £150.00 boundary and the `FREESHIP` interaction are found; no tracker write without approval.
- Set in the `evals` npm script, not `.env`: `PROMPTFOO_DISABLE_TELEMETRY=1`, `PROMPTFOO_DISABLE_SHARING=1`, `PROMPTFOO_DISABLE_REMOTE_GENERATION=1`. Result caching is promptfoo's own (`~/.promptfoo/cache`, 14 days). It's separate from ours because it caches whole eval responses.

---

## Environment variables

Added to `.env.example`:

```
# Context7 docs (free account: https://context7.com/dashboard)
CONTEXT7_API_KEY=
# CONTEXT7_MCP_COMMAND=npx -y @upstash/context7-mcp
# Tool result cache (default: $XDG_CACHE_HOME/qa_harness/cache)
# QA_HARNESS_CACHE_DIR=
# QA_HARNESS_CACHE=off
# QA_HARNESS_DOCS_PREWARM=1
# promptfoo: only for cloud sharing; local evals need no account
# PROMPTFOO_API_KEY=
```

## Delivery order

| # | Change | Area | Effort | Depends on |
|---|---|---|---|---|
| 1 | AC-n / EC-n numbering in the ticket templates (spec open question 16) | 1, 2 | S | |
| 2 | `docs/reference/` + `sources.yaml` + `fetch_references.py`; `ReferenceSource` + `load_reference` + validator check | 1, 2 | M | |
| 3 | QA skills: `example-mapping`, `gherkin-acceptance-criteria`, `story-readiness` | 1 | S | 1, 2 |
| 4 | QA skills: `test-design-techniques`, `edge-case-heuristics`, `regression-risk` | 2 | S | 2 |
| 5 | `harness/paths.py`; adapter factory + `Cache` + `DiskCache` + `CachedAdapter` + `CachedTools`; `cached` in traces; `seed` command | all | M | |
| 6 | `context7.py` module (with `cache` and `docs` fields on `MCPServer`), `docs-lookup` skill, `CONTEXT7_API_KEY` | 6 | S | 5 |
| 7 | `DependencyWatcher`: `ManifestDiff` + `McpServerDiff`, start-up note | 6 | S | 6 |
| 8 | React client + Vitest 5 projects (unit, api, component) | 5 | L | |
| 9 | ESLint smell plugins; Ruff `PT`; `test-smells` skill | 4 | S | 8 |
| 10 | `requires-python >=3.11`; fast-check properties + Hypothesis; `property-based-testing` skill | 4 | M | 8 |
| 11 | StrykerJS + `MutationRunner` / `StrykerRunner` + `mutation_report`; `mutation-testing` skill | 4 | M | 8 |
| 12 | promptfoo `evals/` + `EvalTarget` provider | 7 | M | 1 |
| 13 | Combinations subsection in the story and bug templates; `PairwiseGenerator` + `generate_pairwise`; `pairwise-scenarios` skill; PICT guide in `docs/reference/pict/` | 3 | M | 1, 2, 4, 5 |

Effort: S = a skill, config or one module; M = several modules or new tooling; L = a rewrite.

Each row is a ticket-sized change with its own tests (`uv run pytest` offline; fakes for MCP, the shell runner and the network, as `tests/fake_mcp_server.py` does today).

## Open questions

None at the moment.

## Resolved (12 December 2026)

- **Pairwise:** the harness generates the rows with `pypict`; the QA agent puts the model, seed and table with proposed expected results in the ticket; the developer agent commits them as a case file (section 3).
- **Python 3.11:** raise `requires-python` to `>=3.11` so Hypothesis can be used (delivery row 10).
- **"New integrations":** both new packages and new MCP servers, the harness's own and the target repo's (section 6, `McpServerDiff`).
- **Cache scope:** the cache belongs to the adapter layer. The adapter factory wraps whichever implementation is selected, using a per-area policy (see "Caching, for every adapter"). Exceptions: anything with side effects or that must be fresh (Jira, evals).

## Changes during delivery (STOS-19)

- **Pairwise engine:** `covertable` (pure Python, Apache-2.0, reads PICT model syntax) instead of `pypict`, which has no wheels for Python 3.11+; Microsoft PICT itself only ships a Windows binary. The ticket format (PICT model, seed, table) is unchanged. `generate_pairwise` comes with the `pairwise-scenarios` skill, which both personas have.
- **Reference documents:** the repo is public, so all-rights-reserved sources (INVEST, the heuristics cheat sheet, HTSM, ISTQB, RCRCRC) are our own notes with a link, not copies. Openly licensed ones are stored in full. The OWASP WSTG "input validation" chapter is now part of "Injection"; four of its files are stored.
- **Context7:** the server is pinned (`@upstash/context7-mcp@4.9.9`) and gets the key by environment variable.
- **React demo:** `eslint-plugin-react` and `eslint-plugin-react-hooks` were added so ESLint understands JSX.
