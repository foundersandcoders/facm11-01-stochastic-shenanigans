# Decision table testing

> Notes in our own words on ISTQB CTFL syllabus v4.0.1, section 4.2.3,
> https://istqb.org/certifications/certified-tester-foundation-level-ctfl-v4-0/. Read the syllabus for the full text.

Use when the outcome depends on a **combination of conditions** (business rules), for example delivery type, basket total and discount code together.

1. List the **conditions** (inputs) and **actions** (outcomes).
2. Each column is a **rule**: one combination of condition values and the expected actions. A full table has every combination (2 conditions with 2 values each = 4 columns).
3. **Collapse** columns where a condition makes no difference (mark it `-`), and drop impossible combinations; say why each was dropped.
4. **Coverage** = columns exercised / feasible columns. Each column is at least one test.

What the table finds: combinations nobody specified (an empty action cell is an open question) and contradictions (two rules giving different outcomes for the same inputs).

With three or more independent conditions the full table grows fast; consider pairwise combinations instead (`pairwise-scenarios` skill), keeping full columns for the riskiest rules.
