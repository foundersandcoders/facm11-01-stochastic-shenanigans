---
name: docs-lookup
description: Check a library's or framework's API against its documentation for the version the repo actually uses (Context7), before recommending or writing code or tests that use it. Use when unsure of an API, when a package or MCP server is new or upgraded, or when the start-up note lists new integrations.
---
Use this before you recommend or write code that depends on a library's API you are not certain of: test framework matchers, browser-mode setup, a new package, a major upgrade. Docs come from the Context7 tools (`context7__resolve-library-id`, `context7__query-docs`). If those tools are not available, say so and use the repo's own files (the installed package's README or type definitions under `node_modules/`, or the package's source) instead.

## 1. Find the version the repo uses

Read the lockfile, not just the manifest: `package-lock.json` (or `pnpm-lock.yaml`, `yarn.lock`) for JavaScript, `uv.lock` (or `poetry.lock`, `requirements*.txt`) for Python. Note the exact installed version, for example `vitest 5.1.2`. The manifest's range (`^5.0.0`) is not enough: docs differ between minors.

## 2. Resolve the library once

Call `context7__resolve-library-id` with the library name and a short query about what you need. Pick the result that matches the package (official docs over blog mirrors) and note its id, for example `/vitest-dev/vitest`. Reuse the id for every later query in the conversation; don't resolve the same library twice.

Some ids are already known: the start-up note and the MCP servers list them (for example the Jira Cloud REST API is `/websites/developer_atlassian_cloud_jira_platform_rest_v3`). Use those directly.

## 3. Query by API name and version

Call `context7__query-docs` with the id, the version from step 1, and a query made of **API names and the question**, for example "test.for parameterised tests, Vitest 5" or "page.getByRole options". One focused query beats several broad ones.

## 4. Never send ticket or repo content

Queries leave the machine and are processed by a third party. Never put in a query:

- ticket text, acceptance criteria, customer or business details;
- code from the repo, file paths that reveal internals, error messages with data in them;
- secrets, tokens, URLs with credentials, personal data.

Query with library, version and public API names only. If the question can't be asked without private details, answer from the repo's own files instead.

## 5. Spend calls carefully

The account has a small monthly allowance. Results are cached by the harness, so repeating an identical query is free, but a reworded one is a new call.

- Only look up what you are unsure of; skip APIs the repo already uses the same way elsewhere.
- Prefer one precise query over several exploratory ones.
- Stop when you have the answer.

## 6. Use what you found

- Say which version's docs you checked: "Checked against Vitest 5.1.2 docs: `test.for` passes each case as one argument."
- If the docs contradict how the repo already uses an API, point it out rather than silently following either.
- If the docs don't cover the version the repo uses, say so, and label the advice **lower confidence**.
