# RCRCRC: where to look for regressions

> Notes in our own words on Karen N. Johnson's regression heuristic,
> https://karennicolejohnson.com/2009/11/a-heuristic-for-regression-testing/. Read the original for the full text.

When a change lands, these six questions point at the areas most likely to break. Apply them to the code the ticket touches and to its neighbours (callers, shared modules, the same screen or API).

| Letter | Area | Look for |
|---|---|---|
| **R**ecent | New or recently changed code | Recent commits in the same files or folders (`git log`); features released lately. |
| **C**ore | Essential functions | What must keep working whatever happens: checkout, login, totals, saving data. |
| **R**isky | Inherently risky features | Money, security, data loss, concurrency, complex logic, integrations with other systems. |
| **C**onfiguration-sensitive | Code that depends on settings or environment | Feature flags, environment variables, locale, browser or device differences, external service versions. |
| **R**epaired | Code where bugs were fixed | Past bug tickets in the area; a fix can break again or break something nearby. |
| **C**hronic | Areas that break often | Modules with repeated bug tickets or flaky tests. |

Output for a ticket: the nearby areas at risk, which letter put them there, and the existing tests that should be re-run (or the missing test that would protect them).
