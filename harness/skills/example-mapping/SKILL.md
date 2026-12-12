---
name: example-mapping
description: Draft a ticket's acceptance criteria as an example map (rules, examples per rule, questions) and report the counts as a readiness signal. Use when refining a story or bug, before writing acceptance criteria.
metadata:
  assigned_roles: qa
  references: example-mapping
---
Use this at the start of refinement, before writing the final acceptance criteria. Example Mapping (Matt Wynne, Cucumber) turns a story into four kinds of card. Load the `example-mapping` reference if you need the original description.

| Card | What it is | Where it goes in the ticket |
|---|---|---|
| Story (yellow) | The ticket itself | Title and User Story (author sections; never edit them) |
| Rule (blue) | One business rule or constraint | Acceptance Criteria, one AC-n per rule |
| Example (green) | A concrete case that shows a rule | Under its AC (Gherkin `Example`), or an EC-n if it is an edge case |
| Question (red) | Something nobody can answer from the ticket, code or related tickets | Open Questions, one Q-n each |

## 1. Find the rules

Read the author sections and the code the ticket touches. Write each rule as one plain sentence about behaviour, not implementation: "Express delivery is free when the basket total is more than £150.00", not "add a threshold constant".

- One rule per independent behaviour. If a sentence needs "and", it is probably two rules.
- Include rules the ticket implies but doesn't state, such as existing behaviour that must not change (for example "standard delivery keeps its £75 threshold"). Mark these "(implied)" so the reviewer can confirm them.

## 2. Add examples to each rule

For each rule, write two to four concrete examples with real values: the happy path, the edge either side of any threshold, and one case where the rule does not apply.

- Use exact values from the ticket and the code (currency in pence or two decimals, real product names, real codes such as `FREESHIP`).
- An example you can't decide the outcome of becomes a question, not a guess.
- If a rule has no examples, it is too vague to test: rewrite it or raise a question.

## 3. Capture questions

Every point you can't resolve from the ticket, the code or related tickets is a question card. Write it so the product owner can answer in one line: "Is a basket of exactly £150.00 'more than £150'?", not "clarify the threshold".

## 4. Report the map and the signal

Show the map before turning it into ticket sections:

```
Story: Free express shipping on orders over £150
AC-1 Express delivery is free when the basket total is more than £150.00
  - £150.01, express -> £0.00 delivery
  - £149.99, express -> £14.95 delivery
  - £150.00, express -> ? (Q-1)
AC-2 (implied) Standard delivery keeps its £75 threshold
  - ...
Q-1 Is a basket of exactly £150.00 "more than £150"?
Counts: 2 rules, 5 examples, 1 question
```

Then give the readiness signal in one line:

- **Many questions** (more than about one per rule, or any question that blocks a rule): not ready; the questions must be answered first.
- **Many rules** (more than about six): the story is probably too big; suggest how to split it, one group of rules per story.
- **A rule with no examples**: too vague; say which.
- Otherwise: ready to write acceptance criteria.

## 5. Next

Turn the rules and examples into AC-n with the `gherkin-acceptance-criteria` skill, edge-case examples into EC-n, and questions into Q-n. Keep the numbers from the map (see Stable IDs in the templates README).
