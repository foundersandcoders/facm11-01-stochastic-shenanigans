# Quality criteria

> Notes in our own words on the "Quality Criteria" part of James Bach's Heuristic Test Strategy
> Model v6.3, https://www.satisfice.com/download/heuristic-test-strategy-model. Read the original for the full text.

Ways the product can fail to be good enough, beyond doing the wrong thing. Use them to find risks the acceptance criteria don't mention.

| Criterion | Ask |
|---|---|
| **Capability** | Does it do everything it is meant to, correctly? |
| **Reliability** | Does it keep working under errors, bad input and failures of what it depends on? Does it lose or corrupt data? |
| **Usability** | Can people learn and use it easily? Are messages clear? |
| **Accessibility** | Can people with disabilities use it (keyboard, screen reader, contrast, zoom)? |
| **Charisma** | Is it appealing; does it feel finished? |
| **Security** | Can it be misused to see, change or delete what someone shouldn't? Are inputs validated on the server? |
| **Scalability** | Does it still work with much more data or many more users? |
| **Compatibility** | Does it work on the supported browsers, devices, versions and with existing data? |
| **Performance** | Is it fast enough, and does it stay fast under load? |
| **Installability** | Can it be deployed, upgraded and rolled back safely (migrations, configuration)? |
| **Development** (for the team) | Is it testable, maintainable, observable (logs, metrics)? |
