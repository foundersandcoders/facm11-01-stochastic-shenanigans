---
name: pairwise-scenarios
description: Choose test combinations with pairwise testing when a rule has three or more independent factors; write the model in PICT syntax, generate the rows with generate_pairwise, and fill the Combinations table with expected results. Use when writing a ticket's Testing Strategy (QA) or turning that table into parametrised tests (developer).
metadata:
  references: pict/model-file, pict/constraints, pict/conditional-constraints, pict/seeding, pict/negative-testing
---
Pairwise testing picks a small set of combinations in which **every pair** of values appears at least once. Most defects come from one value or a pair of them, so this finds most combination bugs with far fewer rows: 6 factors with 4 values each is 4,096 combinations, but only about 25 pairwise rows. The generator decides *which* combinations to test; the repo's test runner (Vitest, Playwright) runs them. Load a `pict/*` reference for syntax details.

## When to use it

- A rule has **three or more independent factors** (delivery method, basket band, discount code...). For two factors, a decision table is clearer (`test-design-techniques`).
- Browsers and devices are not factors: they stay Playwright projects, which already run every test once per project.

## QA: write the model and the table

1. **Factors come from the ACs**, one per independent input. **Values come from the partitions and boundaries** you found with `test-design-techniques` (for example `under75, 75to150, exactly150, over150`), so pairwise builds on them.
2. Write the model, one `Factor: value, value` line each, then constraints for combinations that can't happen:
   ```pict
   Delivery: standard, express
   Basket:   under75, 75to150, exactly150, over150
   Code:     none, SHENANIGANS10, FREESHIP

   IF [Code] = "FREESHIP" THEN [Delivery] = "standard";
   ```
   Constraints use `IF ... THEN ...;`, `=`, `<>`, `IN {...}`, `AND`, `OR`. Values with spaces or commas are quoted.
3. Call `generate_pairwise` with the model (seed 0 unless there is a reason). Keep the seed: the same model and seed always give the same rows.
4. Put the model, the seed and the table in the **Combinations** subsection of Testing Strategy. For each row:
   - **Expected:** the outcome, in the ticket's terms (for example "express £0.00").
   - **From:** the AC that decides it (`AC-3`). If no AC decides the row, write `?` in Expected and add a Q-n to Open Questions. Those rows show exactly where the ticket is ambiguous.
5. Mark the few rows worth an end-to-end check with "(e2e)" in From; the rest run at unit or API level.

Don't compute expected results by re-implementing the logic; state what the ticket says should happen.

## Developer: turn the table into tests

1. **Regenerate first.** Call `generate_pairwise` with the ticket's model and seed and check the rows match the ticket's table. If they don't, the table was edited by hand: say so and ask which is right.
2. Copy the model to `tests/cases/<ticket>-<feature>.pict` and the rows to `tests/cases/<ticket>-<feature>.json`:
   ```json
   { "model_sha256": "<sha256 of the .pict file>", "seed": 0,
     "cases": [{ "Delivery": "standard", "Basket": "over150", "Code": "FREESHIP", "expectedShipping": 0, "ac": "AC-3", "e2e": false }] }
   ```
3. Write **one parametrised test** that loops over the rows, with the AC in each test's title: Vitest `test.for(cases.cases)('...$ac', ...)` for most rows; a Playwright spec looping over the rows with `"e2e": true`.
4. **Rows still marked `?` are not turned into tests.** Report them as blocked by their open question.
5. Add a small check that hashes the `.pict` file and compares it with `model_sha256`, so a changed model without regenerated rows fails in CI.

## Report

QA: "Combinations: 3 factors, 12 rows (seed 0); 2 rows undecided (Q-1, Q-2)." Developer: rows turned into tests, rows blocked, and whether the regenerated rows matched the ticket.
