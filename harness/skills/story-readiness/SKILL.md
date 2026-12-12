---
name: story-readiness
description: Check whether a ticket is ready for development using INVEST and the specs watchlist (ambiguity, weasel words, fudge), and report each failed check in one line. Use when refining a ticket, or when asked whether a ticket is ready, too big or unclear.
metadata:
  assigned_roles: qa
  references: invest, test-heuristics-cheat-sheet/specs-watchlist
---
Use this to judge whether a ticket is ready, either on its own or as part of refinement (after the example map, before writing back). Load the `invest` and `test-heuristics-cheat-sheet/specs-watchlist` references for the full checklists.

## 1. INVEST

Check the ticket against each letter. Use the author sections, the example map if you made one, and what you know of the code.

| Check | Fails when |
|---|---|
| Independent | It needs another ticket done first, or shares criteria with one. Name the ticket. |
| Negotiable | The description dictates an implementation without a reason. |
| Valuable | No user or business outcome is stated. |
| Estimable | Open questions block sizing, or the area is unknown. |
| Small | More than about six rules, several user roles, or "and" joining features in the title. |
| Testable | No acceptance criteria, or criteria with no observable outcome. |

## 2. Specs watchlist

Scan the author sections word by word for:

- **Ambiguity:** values or terms two readers could read differently ("more than £150", "recent", "large").
- **Weasel words:** should, may, could, might, usually, ideally, as appropriate.
- **Vague quality words:** fast, easy, intuitive, user-friendly, robust, seamless.
- **Fudge:** TBD, etc., and so on, to be decided, handled later, handled elsewhere.
- **Unbounded lists:** all browsers, any file, every user.
- **Missing negatives:** only the happy path is described.
- **Contradictions:** between sections, or between the ticket and the code.

Quote the exact words you found. Only report a word when it actually leaves the behaviour open; "should" in a sentence that is otherwise exact may be fine.

## 3. Report

One line per failed check, then a verdict. Nothing for checks that pass.

```
Readiness: not ready (2 blocking)
- [blocking] Ambiguity: "more than £150" - is £150.00 included? (Q-1)
- [blocking] Estimable: delivery prices are hard-coded in two places (src/lib/pricing.js:12, client/js/pages/checkout.js:40); which one is the source of truth? (Q-2)
- [minor] Weasel word: "express should work the same way" - same how: the same rule shape, or the same code path?
- [minor] Small: 7 rules; consider splitting the checkout display from the pricing rule.
```

- **blocking:** development can't start without an answer (it changes what gets built or tested). Each blocking line gets a Q-n in Open Questions.
- **minor:** worth fixing, but a developer could proceed with a stated assumption.
- Verdict: "ready", "ready with assumptions" (minor only; list the assumptions), or "not ready (n blocking)".

## Rules

- Never edit the author sections. Suggest the wording change for the author to make.
- Base each finding on the text or the code, with a quote or a `file:line`. Don't report a check as failed on a hunch.
- Keep it short: the report is a checklist, not an essay.
