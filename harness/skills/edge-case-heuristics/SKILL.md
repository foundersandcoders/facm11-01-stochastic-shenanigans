---
name: edge-case-heuristics
description: Find edge cases and risks by walking SFDIPOT, the quality criteria and the test heuristics cheat sheet, tagging each EC with the heuristic and source that found it. Use when writing the Edge Cases & Risks section of a ticket, after the test design techniques.
metadata:
  assigned_roles: qa
  references: htsm, test-heuristics-cheat-sheet/heuristics, data
---
Use this after `test-design-techniques`, which covers the rules themselves. Heuristics find the risks around the rules: data, interruptions, other users, the platform. Walk the lists below; for each item, add an edge case if it applies to this ticket or skip it silently.

## 1. SFDIPOT over the area the ticket touches

Load `htsm/sfdipot`. Answer each element's questions for the code and screens the ticket changes:

- **Structure:** shared modules that other features use (a pricing helper used by cart and checkout).
- **Function:** error handling, messages, background work the ticket implies but doesn't mention.
- **Data:** stored values from before the change (old carts, saved orders), defaults, rounding.
- **Interfaces:** every place the result shows up (cart, checkout, confirmation, emails, API).
- **Platform:** browsers, mobile, configuration and environment variables.
- **Operations:** rare paths, keyboard and screen reader use, very long sessions.
- **Time:** expiry, time zones, prices or codes changing during a session, concurrency.

Then skim `htsm/quality-criteria` for risks the ACs don't cover (security, accessibility, performance, compatibility).

## 2. The cheat-sheet heuristics

Load `test-heuristics-cheat-sheet/heuristics` and go through it: Goldilocks; count 0, 1, many; some, none, all; position; CRUD; follow the data; dependencies; constraints; interruptions; starvation; sequences; multi-user; flood; never and always; configurations.

"Never and always" is often the most valuable: write down what must never happen (charge twice, show a different total in cart and checkout) and what must always hold (total = items + delivery - discounts), then look for ways to break it.

## 3. Input fields

For each input the ticket adds or changes (text, numbers, codes, dates, names, addresses), use the data type attacks in the cheat sheet, and pick specific values from:

- `data/blns.txt`: strings that commonly break software (empty, unicode, scripts, SQL).
- `data/falsehoods.md`: wrong assumptions about names, time, money and addresses.
- `data/owasp-wstg-*`: injection, mass assignment, unicode normalisation and parameter pollution, for inputs that reach the server.

Pick two or three values that are relevant, not the whole list. Say which list they came from.

## 4. Write each edge case

```
- **EC-3** Basket drops below £150 after express is chosen (removing an item at checkout): delivery charge must update (source: inferred; heuristic: sequences)
- **EC-4** Discount code typed with a trailing space: "FREESHIP " (source: codebase, src/lib/validation.js:14; heuristic: data type attacks, blns.txt)
```

- Number on from the last EC; never renumber.
- **Source:** codebase (with `file:line`), related ticket (with its key), or inferred.
- **Heuristic:** the item that found it, so a reviewer can see it was considered.
- One line each. State the expected behaviour if the ticket or code decides it; otherwise add a Q-n.

## Keep it relevant

- Ten sharp edge cases beat forty generic ones. Drop anything that would be true of every feature ("test on slow networks") unless this ticket makes it more likely.
- Prefer edge cases backed by the code or a past bug over inferred ones; mark inferred ones as such.
- Accessibility and security edges belong here when the ticket changes a screen or an input; otherwise skip them.
