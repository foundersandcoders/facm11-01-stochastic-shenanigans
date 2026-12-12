# Equivalence partitioning

> Notes in our own words on ISTQB CTFL syllabus v4.0.1, section 4.2.1,
> https://istqb.org/certifications/certified-tester-foundation-level-ctfl-v4-0/. Read the syllabus for the full text.

Split every input (and output) into **partitions**: groups of values the system should treat the same way. One test value per partition is enough, because any value in a partition should behave like the others.

- Make **valid** and **invalid** partitions. "Basket total" might be: negative (invalid), 0 to £150.00, over £150.00, non-numeric (invalid).
- Partitions of one input must not overlap and together must cover all values.
- Test **one invalid partition at a time**; combining two invalid values hides which one was rejected.
- **Coverage** = partitions exercised / partitions identified. Aim for 100%; with several inputs, each partition needs at least one test (they can share tests: "each choice" coverage).
- Partitions come from the rules in the ticket and from the code (an `if` is a partition boundary). If the ticket doesn't say which partition a value belongs to, that is an open question.

Next step: boundary value analysis on the edges of ordered partitions.
