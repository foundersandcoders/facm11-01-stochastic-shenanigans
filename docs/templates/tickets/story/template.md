# [Story] <short title in user-value terms>

<!-- Author sections -->

## User Story
As a <type of user>, I want <capability>, so that <benefit>.

## Description
<What the feature is trying to achieve and why. Link designs, specs, or discussions.>

## Scope
- In scope: <...>
- Out of scope: <...>

## Context
<Background, constraints, dependencies, relevant product decisions.>

<!-- Agent sections -->

## Acceptance Criteria
<!-- qa-agent:begin acceptance-criteria -->
_Number each criterion AC-1, AC-2, ... Given/When/Then statements covering the happy path and each in-scope behaviour. Each must be testable._
- **AC-1** <criterion>
<!-- qa-agent:end acceptance-criteria -->

## Edge Cases & Risks
<!-- qa-agent:begin edge-cases -->
_Number each EC-1, EC-2, ... Boundaries, error paths, permissions, concurrency, empty/large data, accessibility, backward compatibility._
- **EC-1** <edge case or risk> (source: <codebase | related ticket | inferred>)
<!-- qa-agent:end edge-cases -->

## Testing Strategy
<!-- qa-agent:begin testing-strategy -->
_Unit, integration and E2E recommendations mapped to acceptance criteria. Prefer the lowest level that gives confidence. Ground E2E advice in the repo's documented conventions. Refer to criteria and edge cases by id (AC-n, EC-n)._
- **AC-1**: <test level> because <reason>
### Combinations (pairwise, seed 0)
_Optional: only when a rule has three or more independent factors. The model in PICT syntax, then the table from generate_pairwise with an expected result and its source for each row (`?` plus a Q-n when no AC decides it)._

```pict
<Factor>: <value>, <value>
```

| # | <Factor> | Expected | From |
|---|---|---|---|
<!-- qa-agent:end testing-strategy -->

## Related Tickets
<!-- qa-agent:begin related-tickets -->
_Overlapping, conflicting, or prerequisite tickets; past bugs in the same area._
<!-- qa-agent:end related-tickets -->

## Open Questions
<!-- qa-agent:begin open-questions -->
<!-- qa-agent:end open-questions -->
