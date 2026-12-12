# State transition testing

> Notes in our own words on ISTQB CTFL syllabus v4.0.1, section 4.2.4,
> https://istqb.org/certifications/certified-tester-foundation-level-ctfl-v4-0/. Read the syllabus for the full text.

Use when behaviour depends on **what happened before**: carts, checkouts, orders, logins, anything with a status.

1. Draw or list the **states** (empty cart, cart with items, checkout, paid, cancelled), the **events** that move between them (add item, pay, cancel) and any **guards** (only if stock is available) and **actions** (send email).
2. A **state table** lists every state against every event; empty cells are **invalid transitions** the system must reject or ignore.
3. Coverage levels, weakest first:
   - **All states:** every state visited at least once.
   - **Valid transitions (0-switch):** every valid transition exercised at least once. The usual target.
   - **All transitions:** every valid transition, plus an attempt at every invalid one.
4. Each test is a sequence of events from a start state, with the expected state after each step.

What it finds: missing transitions (what happens if you pay twice, or go back after paying?) and states the ticket never mentions.
