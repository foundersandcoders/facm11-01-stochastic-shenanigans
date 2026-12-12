---
name: gherkin-acceptance-criteria
description: Write a ticket's acceptance criteria as numbered Gherkin rules (AC-n) with concrete examples. Use when writing or rewriting the Acceptance Criteria section of a story, bug, task or chore.
metadata:
  assigned_roles: qa
  references: gherkin/rule, gherkin/example, gherkin/steps, gherkin/scenario-outline
---
Use this when writing the Acceptance Criteria section. Each acceptance criterion is one Gherkin `Rule` with the `Example`s that show it. This is the written form of an example map (`example-mapping` skill); start from the map if you made one. Load a `gherkin/*` reference when you need the exact syntax.

## Format

Inside the `acceptance-criteria` markers, one block per criterion:

````markdown
- **AC-1** Express delivery is free when the basket total is more than £150.00
  ```gherkin
  Rule: AC-1 Express delivery is free when the basket total is more than £150.00

    Example: Just over the threshold
      Given a basket totalling £150.01
      When the customer chooses express delivery
      Then the delivery charge is £0.00

    Example: Just under the threshold
      Given a basket totalling £149.99
      When the customer chooses express delivery
      Then the delivery charge is £14.95
  ```
````

- The bold line is the rule in one sentence, so the ticket reads well in trackers that don't render code blocks.
- `Rule:` repeats the id and the sentence, so the Gherkin can be copied into a `.feature` file unchanged.
- Number criteria AC-1, AC-2, ... and never renumber them across versions (Stable IDs in the templates README). A dropped criterion is struck through with the reason.

## Writing the steps

- **Given** sets up state (basket contents, user role, existing data). **When** is one action by one actor. **Then** is an observable outcome: something on screen, in the API response, or stored.
- Use concrete values, not descriptions: "£150.01", not "a large basket"; "the code `FREESHIP`", not "a valid code".
- Describe behaviour, not the UI mechanics: "When the customer chooses express delivery", not "When they click the second radio button". Clicks belong in tests, not criteria.
- One `When` per example. If you need two, it is two examples or a `Given` that sets up the first action's result.
- `And` and `But` continue the previous step type; don't start an example with them.
- Use `Scenario Outline` with an `Examples` table only when the same steps run with several value sets (for example, three basket totals around a boundary). Keep tables under about six rows; more is a sign for pairwise combinations (`pairwise-scenarios`) or a decision table in Testing Strategy.

## What each criterion must have

- At least one example where the rule applies and one where it doesn't.
- Exact boundaries from the ticket's wording. If the wording leaves a boundary unclear ("more than £150"), write the example with `?` as the outcome and add a Q-n, rather than choosing.
- Testable outcomes only. Replace vague words (fast, easy, clear) with a measurable result, or raise a question.
- For bugs: one criterion that the original steps to reproduce now give the expected behaviour, and one that the adjacent behaviour is unchanged.
- For chores: usually one light criterion ("behaviour is unchanged; the build and tests pass") plus anything specific to the chore.

## Check before presenting

- Every rule from the example map has an AC; every AC has examples.
- No AC mentions implementation details (tables, functions, constants).
- Every `?` outcome has a matching Q-n in Open Questions.
- Edge cases that aren't part of a rule's normal behaviour go in Edge Cases & Risks as EC-n, not as extra examples here.
