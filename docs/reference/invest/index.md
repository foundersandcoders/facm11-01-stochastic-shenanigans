# INVEST: is this a good story?

> Notes in our own words on Bill Wake, "INVEST in Good Stories, and SMART Tasks" (2003),
> https://xp123.com/invest-in-good-stories-and-smart-tasks/. Read the original for the full text.

A story that passes all six checks is usually ready to estimate and build.

| Letter | Check | Warning signs in a ticket |
|---|---|---|
| **I**ndependent | Can be built and released without waiting for another story; no hidden ordering. | "after X is done", "together with STOS-n", shared acceptance criteria across tickets. |
| **N**egotiable | Describes the need, not a fixed contract; details are settled in conversation. | Pixel-level instructions or an implementation dictated in the description with no reason. |
| **V**aluable | A user or customer would notice and care; not a purely technical layer. | "Create the table", "add the endpoint" with no user outcome. |
| **E**stimable | The team knows enough to size it. | Unknown domain rules, unanswered questions, unfamiliar technology with no spike. |
| **S**mall | Fits comfortably in an iteration; a few days of work. | Many rules (acceptance criteria), "and" in the title, several user roles. |
| **T**estable | Someone can say clearly whether it is done. | Vague words (fast, easy, intuitive, user-friendly), no acceptance criteria. |

Splitting hints when a story is not Small: split by rule (one AC per story), by user role, by happy path first and variations later, or by data (one type of input first).
