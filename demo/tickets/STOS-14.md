# [Story] Free express shipping on orders over £150

<!-- Copy of Jira STOS-14, the end-to-end test ticket for qa_harness:
     https://stochastic-shenanigans.atlassian.net/browse/STOS-14 -->

<!-- Author sections -->

## User Story
As a customer placing a big order, I want express shipping to be free when I spend more than £150, so that I get my things faster without paying extra.

## Description
Standard shipping already becomes free over £75; express should work the same way, just with a higher threshold. Today express costs £14.95 whatever the order size.

## Scope
- In scope: the express shipping price on the Stochastic Shenanigans storefront (`demo/stochastic-store`).
- Out of scope: <...>

## Context
<Background, constraints, dependencies, relevant product decisions.>

<!-- Agent sections -->

## Acceptance Criteria
<!-- qa-agent:begin acceptance-criteria -->
_Given/When/Then statements covering the happy path and each in-scope behaviour. Each must be testable._
<!-- qa-agent:end acceptance-criteria -->

## Edge Cases & Risks
<!-- qa-agent:begin edge-cases -->
_Boundaries, error paths, permissions, concurrency, empty/large data, accessibility, backward compatibility._
<!-- qa-agent:end edge-cases -->

## Testing Strategy
<!-- qa-agent:begin testing-strategy -->
_Unit, integration and E2E recommendations mapped to acceptance criteria. Prefer the lowest level that gives confidence. Ground E2E advice in the repo's documented conventions._
<!-- qa-agent:end testing-strategy -->

## Related Tickets
<!-- qa-agent:begin related-tickets -->
_Overlapping, conflicting, or prerequisite tickets; past bugs in the same area._
<!-- qa-agent:end related-tickets -->

## Open Questions
<!-- qa-agent:begin open-questions -->
<!-- qa-agent:end open-questions -->
