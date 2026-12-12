# SFDIPOT: product elements

> Notes in our own words on the "Product Elements" part of James Bach's Heuristic Test Strategy
> Model v6.3, https://www.satisfice.com/download/heuristic-test-strategy-model. Read the original for the full text.

Walk the seven elements for the part of the product a ticket touches. Each prompt below is a question to answer, not a test to write; add an edge case only when the answer reveals a risk.

| Element | Questions |
|---|---|
| **Structure** (what it's made of) | Which code, files, services and third-party parts are involved? What is shared with other features and might break them? |
| **Function** (what it does) | Every action the feature performs, including calculations, validation, error handling, messages and anything it does in the background. |
| **Data** (what it processes) | Inputs, outputs, stored and default values; their types, sizes, formats; empty, invalid, huge and boundary values; data created by older versions. |
| **Interfaces** (how it connects) | The UI, the API, files, events and other systems it talks to; what happens when one of them is slow, down or returns something unexpected? |
| **Platform** (what it depends on) | Browsers, devices, operating systems, runtime versions, external services, configuration. |
| **Operations** (how it's used) | Who uses it, how often, in what order; common and rare paths; misuse; accessibility; very long sessions. |
| **Time** (when things happen) | Time zones, dates, timeouts, race conditions, concurrency, things that expire, actions repeated quickly or after a long gap. |
