# [Bug] <short, specific title>

<!-- Author sections -->

## Summary
<One or two sentences: what is broken and who is affected.>

## Steps to Reproduce
1. <step>
2. <step>

## Expected Behaviour
<What should happen.>

## Actual Behaviour
<What happens instead. Include error messages, logs, screenshots.>

## Environment
- Version / commit: <...>
- Platform / browser / OS: <...>
- Environment (prod, staging, local): <...>
- Frequency: <always | intermittent (rate) | once>

## Severity & Impact
<Users affected, data loss, workaround available?>

<!-- Agent sections -->

## Acceptance Criteria
<!-- qa-agent:begin acceptance-criteria -->
_Number each criterion AC-1, AC-2, ... Given/When/Then statements. Must include: the original repro no longer fails, and no regression in adjacent behaviour._
- **AC-1** <criterion>
<!-- qa-agent:end acceptance-criteria -->

## Edge Cases & Risks
<!-- qa-agent:begin edge-cases -->
_Number each EC-1, EC-2, ... Variants of the failure, similar code paths with the same flaw, data already corrupted by the bug._
- **EC-1** <edge case or risk> (source: <codebase | related ticket | inferred>)
<!-- qa-agent:end edge-cases -->

## Testing Strategy
<!-- qa-agent:begin testing-strategy -->
_Must include a regression test at the lowest level that reproduces the bug. List unit / integration / E2E recommendations and existing tests to re-run. Refer to criteria and edge cases by id (AC-n, EC-n)._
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
_Duplicates, earlier occurrences, the change that introduced the bug._
<!-- qa-agent:end related-tickets -->

## Open Questions
<!-- qa-agent:begin open-questions -->
<!-- qa-agent:end open-questions -->
