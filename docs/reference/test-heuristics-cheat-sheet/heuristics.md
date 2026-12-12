# Test heuristics

> Notes in our own words on the Test Heuristics Cheat Sheet (Elisabeth Hendrickson, James Lyndsay and
> Dale Emery; see also Hendrickson, *Explore It!*, 2013), now kept by Ministry of Testing:
> https://www.ministryoftesting.com/insights/test-heuristics-cheat-sheet. Read the original for the full text.

Apply each one to the feature; it either suggests an edge case or it doesn't.

| Heuristic | Try |
|---|---|
| **Boundaries** | The value exactly on each limit, one step below, one step above (integer pence, max length, date edges). |
| **Goldilocks** | Too small, too big, just right: for numbers, lengths, file sizes, list sizes. |
| **Count: 0, 1, many** | No items, exactly one, lots (and the maximum, if there is one). |
| **Some, none, all** | Select some options, none, every one; permissions granted partly, none, all. |
| **Position** | Beginning, middle, end of a list, string or sequence. |
| **CRUD** | Create, read, update, delete every entity the feature touches; each one alone and in combination. |
| **Follow the data** | Track a value through entry, storage, display, export; is it the same everywhere (rounding, encoding, time zone)? |
| **Dependencies** | What must exist first? Delete or change the thing this depends on. |
| **Constraints** | Break every rule the input has (required, unique, format, range) one at a time. |
| **Interruptions** | Navigate away, refresh, close, lose the network, time out in the middle of an action. |
| **Starvation** | Run with little memory, disk, bandwidth or a slow dependency. |
| **Sequences and state** | Do steps out of order, repeat a step, go back; list the states and try each transition, valid and invalid. |
| **Multi-user** | Two users or tabs change the same thing at once; one deletes what the other is editing. |
| **Flood** | Double-click submit, repeat requests quickly, paste huge input. |
| **Never and always** | Things that must never happen (charge twice, lose data) and must always hold (total = sum of parts); try to break them. |
| **Configurations** | Different browsers, devices, locales, feature flags, roles. |

## Data type attacks

| Type | Try |
|---|---|
| **Numbers** | 0, negative, very large, decimals where integers are expected, leading zeros, non-numeric, rounding (0.1 + 0.2), currency with more than two decimals. |
| **Strings** | Empty, whitespace only, leading or trailing spaces, very long, accents and emoji, right-to-left text, quotes, HTML and script tags, SQL fragments. See `data/blns.txt`. |
| **Dates and times** | Leap day, 29-31 in short months, midnight, end of month or year, time zone and daylight saving changes, past and far future, different formats. See `data/falsehoods.md`. |
| **Names and addresses** | Single names, very long names, apostrophes and hyphens, non-Latin scripts, addresses without a postcode. See `data/falsehoods.md`. |
| **Files and paths** | Empty file, huge file, wrong type with the right extension, spaces and unicode in names, missing or read-only folder. |
