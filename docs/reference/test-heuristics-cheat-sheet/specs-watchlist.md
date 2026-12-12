# Specs and designs watchlist

> Notes in our own words on the "Specs/Designs Watchlist" in the Test Heuristics Cheat Sheet
> (Elisabeth Hendrickson, James Lyndsay and Dale Emery), now kept by Ministry of Testing:
> https://www.ministryoftesting.com/insights/test-heuristics-cheat-sheet. Read the original for the full text.

Words and patterns in a ticket that hide untestable or unfinished requirements. Each one found is an open question or a rewrite of the criterion.

| Watch for | Examples | Why it matters | What to ask |
|---|---|---|---|
| **Ambiguity** | "more than £150" (is £150.00 included?), "recent orders", "large files" | Two readers build two different things. | Which exact value, range or list? |
| **Weasel words** | should, may, could, might, usually, normally, ideally, as appropriate | Optional language can't fail a test. | Must it happen? What happens when it doesn't? |
| **Vague quality words** | fast, easy, intuitive, user-friendly, robust, secure, seamless | No pass or fail line. | What measurable target (time, steps, standard)? |
| **Fudge** | TBD, to be decided, etc., and so on, resolved later, handled elsewhere | Scope is unknown, so the work can't be estimated or tested. | What exactly, and who decides by when? |
| **Unbounded lists** | "supports all browsers", "any file type", "all users" | Impossible to test exhaustively; the real list is smaller. | Which ones must work? Which are out of scope? |
| **Missing negative** | Only the happy path is described | Error handling gets invented during development. | What happens on invalid input, failure, timeout? |
| **Implicit actors and state** | "the user", "the order", passive voice ("is updated") | Unclear who does what, from which state. | Which role? Starting from which state? |
| **Contradictions** | Two sections, or the ticket and the code, disagree | One of them is wrong. | Which is correct? |
