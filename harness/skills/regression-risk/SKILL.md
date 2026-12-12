---
name: regression-risk
description: Find the nearby areas a ticket could break with the RCRCRC heuristic (recent, core, risky, configuration-sensitive, repaired, chronic) and name the existing tests to re-run. Use when writing the regression part of Edge Cases & Risks or Testing Strategy.
metadata:
  assigned_roles: qa
  references: rcrcrc
---
Use this for the "regression risk in nearby areas" part of refinement. Load `rcrcrc` for the heuristic itself.

## 1. Find the neighbourhood

Start from the code the ticket will change (from the description, or by searching for the feature's names). Its neighbours are:

- callers and callees of the functions that change;
- other features that use the same module, data or API endpoint;
- other screens that show the same value (a delivery price shown in the cart, checkout and confirmation).

Use `search_files`, `read_file` and read-only `git` commands (`git log`, `git blame`).

## 2. Walk RCRCRC

For each neighbour, ask the six questions. Keep only the ones with evidence.

| Letter | Evidence to look for |
|---|---|
| **Recent** | `git log --since="1 month ago" -- <path>`: files changed lately. |
| **Core** | Paths that must always work: checkout, totals, login, saving data. |
| **Risky** | Money, security, data loss, concurrency, complex conditions, integrations. |
| **Configuration-sensitive** | Environment variables, feature flags, locale, browser or device differences. |
| **Repaired** | Past bug tickets in the area (search the tracker by component or keyword), or commits whose message says "fix". |
| **Chronic** | Areas with several bug tickets, or tests that are skipped or marked flaky. |

## 3. Name the tests

For each area at risk, find the existing tests that protect it (search the test folders for the function, route or `data-testid`) and say whether they are enough:

- **covered:** existing tests that should be re-run, with their paths.
- **gap:** no test protects the behaviour; recommend one at the lowest level that would catch the break.

## 4. Write it down

In Edge Cases & Risks, one EC per area at risk:

```
- **EC-5** Standard delivery's £75 threshold shares the pricing helper being changed (source: codebase, src/lib/pricing.js:18; RCRCRC: core, risky)
```

In Testing Strategy, a short regression list:

```
Regression (RCRCRC):
- Re-run tests/unit/pricing.test.js and tests/api/checkout.test.js (EC-5)
- Gap: no test checks the delivery price on the confirmation page; add an e2e assertion (EC-6)
```

## Keep it short

- Three to six areas is typical. If everything looks at risk, rank by evidence and keep the top ones.
- Every area needs a reason from the code, the history or the tracker. Don't list areas just because they exist.
