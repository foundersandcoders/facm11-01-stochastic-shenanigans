---
name: test-design-techniques
description: Derive edge cases for each acceptance criterion with equivalence partitioning, boundary value analysis, decision tables or state transitions, and say which technique found each one. Use when writing the Edge Cases & Risks or Testing Strategy section of a ticket.
metadata:
  assigned_roles: qa
  references: istqb-ctfl
---
Use this after the acceptance criteria are drafted. For each AC, pick the technique that fits its shape, apply it, and turn what it finds into examples (in the AC), edge cases (EC-n) or questions (Q-n). Load an `istqb-ctfl/*` reference for the detail of a technique.

## Pick the technique

| The rule depends on | Use | Reference |
|---|---|---|
| One input with groups of values treated alike (types of code, user roles, product categories) | Equivalence partitioning | `istqb-ctfl/equivalence-partitioning` |
| A number, length, date or count with limits ("over £150", "up to 50 characters") | Boundary value analysis (after partitioning) | `istqb-ctfl/boundary-value-analysis` |
| Several conditions together deciding the outcome (delivery type and basket total and discount code) | Decision table | `istqb-ctfl/decision-tables` |
| What happened before (cart, checkout, order status, login) | State transitions | `istqb-ctfl/state-transitions` |

Most rules need two: partitions plus boundaries for a threshold, or a decision table whose conditions each have boundaries.

## Apply it

**Partitions.** List valid and invalid partitions for each input, from the ticket and from the code (each `if` or `switch` in the code the ticket touches is a partition edge). One value per partition. Invalid partitions one at a time.

**Boundaries.** Use the smallest step the data has: 1p for money stored in pence, one character, one day. Use 3-value boundaries (below, on, above) for money, security and anything with a history of bugs; 2-value otherwise. Read the ticket's wording for which side the boundary is on; if it is unclear, the on-boundary value becomes a Q-n with `?` as its outcome.

**Decision table.** Conditions as rows, one column per combination, the expected outcome in each column. Collapse columns where a condition doesn't matter (`-`) and drop impossible ones with the reason. An outcome nobody specified is a question. With three or more independent conditions, offer pairwise combinations (`pairwise-scenarios`) in the Testing Strategy instead of a full table.

**State transitions.** List states, events and guards. Cover every valid transition at least once, and try the invalid ones that a user can actually trigger (pay twice, go back after paying, edit a cancelled order).

## Write it down

Each edge case says which technique found it, so a reviewer can see what was considered:

```
- **EC-1** Basket of exactly £150.00 with express delivery: outcome depends on Q-1 (source: codebase; technique: 3-value BVA on AC-1)
- **EC-2** FREESHIP code with express delivery over £150: which discount wins? (source: codebase, src/lib/discounts.js:22; technique: decision table on AC-1, AC-3)
```

- Values inside a rule's normal behaviour (£150.01 is free) are examples under the AC, not edge cases.
- Values that test the edges, interactions or failures are EC-n.
- In Testing Strategy, give the lowest test level that can check each one: boundaries on a pricing function are unit tests, not end-to-end.

## Keep it proportionate

- Don't partition inputs the ticket doesn't touch.
- Prefer a small table with a reason for every column over a big one with no reasons.
- If a technique finds nothing new for an AC, skip it silently.
