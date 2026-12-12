---
name: test-smells
description: Check spec files you wrote or changed for test smells (weak assertions, over-mocking, conditionals in tests, sleeps, focused tests) and run the repo's linter on them. Use after writing or editing tests, before reporting them as done.
metadata:
  assigned_roles: dev
---
Use this after writing or changing spec files, before you report them. It follows Vitest's "writing tests with AI" checklist, and the lint rules the demo repo enforces (`@vitest/eslint-plugin`, `eslint-plugin-playwright`, `eslint-plugin-testing-library`; Ruff `PT` for Python).

## 1. Read each test you wrote

For every test, check:

- **Weak assertions.** `toBeTruthy()`, `toBeDefined()`, `not.toBeNull()`, or only checking a call happened. Assert the actual value: the total, the message, the arguments. A test that would pass with the bug still in place is not a test.
- **No assertion at all.** Every test must assert something (supertest's `.expect(status)` counts).
- **Conditionals in tests.** `if`, ternaries or `try/catch` around `expect`. A test has one path; split it or use `test.each` / `test.for`.
- **Over-mocking.** Mocking the module under test, or so much around it that the test only checks the mocks. Mock at the boundary (network, API client, clock), not internal helpers.
- **`jest.fn` / `jest.mock`** in a Vitest repo: use `vi.fn` / `vi.mock`.
- **Mocks not restored.** `vi.spyOn`, fake timers or stubbed globals without `vi.restoreAllMocks()`, `vi.useRealTimers()` or `vi.unstubAllGlobals()` (or the matching config option).
- **Sleeps.** `setTimeout` waits, `page.waitForTimeout`. Wait for a condition instead: a web-first assertion, `expect.poll`, `vi.waitFor`, or the event.
- **Forced actions.** Playwright `{ force: true }` hides real problems (covered or disabled elements).
- **Focused or skipped tests.** `test.only`, `describe.only`, `it.skip` left in.
- **Identical titles.** Two tests with the same name in one file.
- **Snapshot dumping.** Large snapshots nobody reads; assert the few values that matter.
- **Python (pytest):** `assert a and b` (split it so failures say which), `pytest.raises(Exception)` without `match`, parametrize names as a string list.

## 2. Run the linter on the files you wrote

Find the repo's lint command (`package.json` scripts, `pyproject.toml`, `Makefile`, CI config). For the demo store: `npm run lint`. For Python: `uv run ruff check <files>`. Run it on the files you wrote (the developer approves the command). Fix every error in your own files. Don't change lint config or other people's tests to make it pass; report those instead.

## 3. Run in run mode, not watch mode

Use `vitest run` (or the repo's `npm test`), never bare `vitest`, which starts watch mode and never exits.

## 4. Report

List what you changed because of this check, one line each, for example:

```
- tests/unit/pricing.test.js:42 replaced toBeTruthy() with toBe(1495)
- tests/e2e/checkout.spec.js:18 replaced waitForTimeout(500) with expect(total).toHaveText('£19.95')
- npm run lint: clean
```

If a smell is deliberate (for example a mock that can't be avoided), leave it and say why in one line.
