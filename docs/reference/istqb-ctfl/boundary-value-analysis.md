# Boundary value analysis

> Notes in our own words on ISTQB CTFL syllabus v4.0.1, section 4.2.2,
> https://istqb.org/certifications/certified-tester-foundation-level-ctfl-v4-0/. Read the syllabus for the full text.

Defects cluster at the edges of ordered partitions (off-by-one, `>` instead of `>=`). For each boundary, test the values on and next to it, using the smallest step the data allows (1 pence, 1 character, 1 second).

- **2-value BVA:** the boundary value and its nearest neighbour in the next partition. For "free express over £150": £150.00 and £150.01.
- **3-value BVA:** the boundary and both neighbours: £149.99, £150.00, £150.01. Catches more defects (for example a boundary written as `==`); use it where the risk is higher.
- Every partition has two boundaries (minimum and maximum), including limits nobody wrote down: 0, the maximum length, the largest number the field holds.
- **Coverage** = boundary values exercised / boundary values identified.
- Wording like "more than", "up to", "at least" decides which side the boundary is on. If the ticket is unclear, write the boundary value as an open question instead of guessing.
