---
name: property-based-testing
description: Write property-based tests (fast-check for JavaScript, Hypothesis for Python) for logic with many possible inputs, such as prices, parsing, validation or round trips. Use when an acceptance criterion or edge case states a rule that should hold for all inputs, not just a few examples.
metadata:
  assigned_roles: dev
  references: fast-check-skill
---
Use this when a rule should hold for **every** input in a range: totals add up, a value never goes negative, parsing then printing gives the input back. Example tests check a few chosen cases; a property test generates hundreds and shrinks any failure to the smallest example. Trimmed from fast-check's `javascript-testing-expert` skill (MIT; load the `fast-check-skill/SKILL` reference for the full guidance). **The repo's own conventions win**: follow its file layout, naming and helpers.

## When to use it

- An AC or EC says "always", "never", "for any": "the total is never negative", "a discount never exceeds the subtotal".
- Money, dates, parsing, serialisation, sorting, validation: anything with many inputs and arithmetic.
- Not for UI flows or one-off examples; keep those as example tests. Use both: a few examples for the documented cases (including the boundaries from the ticket), properties for the rule in general.

## Tools

- **JavaScript (Vitest):** `fast-check` with `@fast-check/vitest`: `import { test, fc } from '@fast-check/vitest'`, then `test.prop([arbitraries])('name', (a, b) => { ... })`. Use `fc.assert(fc.property(...))` directly only if the repo already does.
- **Python (pytest):** `hypothesis`: `@given(st.integers(), st.text())` on a test function.

## Writing properties

Pick the property type that fits:

1. **Always true whatever the input:** `total >= 0`; the output is an integer.
2. **Derived from the input:** `total === subtotal - discount + shipping`; the sorted list has the same elements.
3. **Restricted inputs with a known outcome:** for any subtotal at or above the threshold, standard shipping is free.
4. **Round trip:** parse(print(x)) equals x; encode then decode.
5. **Compare with a simpler version:** the fast function agrees with an obvious slow one.
6. **Monotonic:** spending more never makes shipping dearer.

Rules:

- **Don't re-implement the code in the test.** Build inputs whose expected outcome you know, and assert characteristics of the result, not its exact value.
- **Use the widest arbitraries the rule allows.** No `maxLength`, `min` or `max` unless the code requires them (money in pence: `fc.integer({ min: 0 })` if negative is invalid input).
- **Generate valid values directly** (`fc.integer({ min: 1 })`, `fc.nat()`, `.map(...)`) instead of `.filter` or `fc.pre`, which throw away inputs and slow the run.
- **One rule per property**, named after the rule: `'a discount never exceeds the subtotal'`.
- **Keep runs deterministic and fast.** Default run counts are fine; don't raise them without a reason. Never depend on the clock or network inside a property.

## When a property fails

- Read the shrunk counterexample: it is the smallest input that breaks the rule.
- Decide whether it is a **product defect** (report it with the counterexample; don't change the code), a **wrong property** (the rule doesn't actually hold, for example the ticket allows it; fix the test and say why), or an **arbitrary that's too wide** for valid input (narrow it only if the code documents that limit).
- Add the counterexample as a plain example test so it stays covered (Hypothesis: `@example(...)`).

## Report

In the spec assertions list, mark property tests clearly, with the AC or EC they cover:

```
EC-3 Totals stay consistent for any cart
- [new] property: total = subtotal - discount + shipping, for any lines, discount and method (tests/unit/pricing.properties.test.js, unit)
```
