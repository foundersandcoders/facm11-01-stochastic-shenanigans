---
name: mutation-testing
description: After writing specs, run mutation testing on the changed source files with mutation_report and make sure every new assertion catches a real break. Use after the agreed specs are written and passing, before reporting them as done.
metadata:
  assigned_roles: dev
---
Use this after the agreed specs are written and pass. A passing test proves little on its own: mutation testing changes the code in small ways (flips `>` to `>=`, empties a string, removes a call) and checks that some test fails each time. A **surviving** mutant is a change no test noticed. Spec rule: every `[new]` assertion must fail if the behaviour it covers breaks.

## 1. Run it on the changed source files only

Call `mutation_report` with the **source** files the change touched (not test files), for example `["src/lib/pricing.js"]`. The developer approves the run. It is slow the first time (minutes); an identical second run comes from the cache, and any edit to the code, tests, Stryker config or lockfile makes it run fresh.

If the tool is unavailable (not a JavaScript project, no Stryker config, or it fails), say so, give the developer the command to run (`npx stryker run --mutate <files>`), and continue without it. Don't install or configure Stryker yourself.

## 2. Read the survivors

Each line is `file:line Mutator -> replacement (survived | not covered by any test)`.

- **Not covered:** no test runs that line at all. If it belongs to an AC or EC in scope, a spec is missing.
- **Survived on an AC or EC line:** tests run the line but don't check its result well enough. This is the important case.
- **Survived elsewhere** (log messages, labels, unrelated code): note it, but don't chase it.
- **Equivalent mutants:** sometimes the change makes no observable difference (for example `>=` vs `>` where the boundary value can't occur). Say why it is equivalent instead of writing a test for it.

## 3. Check your new assertions

For every `[new]` assertion in the agreed list, there should be at least one mutant on the code it covers that it kills. If an assertion kills nothing, it is probably too weak (see `test-smells`); say so.

## 4. Propose, don't just add

Turn each relevant survivor into a **proposed** assertion in the next version of the spec list, with the AC or EC it protects:

```
Version 3 (from mutation testing: 2 survivors on AC lines)
AC-1 Express delivery is free over £150
- [new] a basket of exactly £150.00 pays £14.95 for express (kills src/lib/pricing.js:26 EqualityOperator `>=`)
EC-2 Labels
- not tested: src/lib/pricing.js:4 StringLiteral (the method label is display text; covered by e2e)
```

The developer agrees to the new version as usual before you write anything. Never change product code to kill a mutant.

## 5. Report

After the run, add one line to your report: the score on the changed files, how many survivors were on AC/EC lines, and what you did about each.
