# facm11-01-stochastic-shenanigans
FACM11 Stochastic Shenanigans, project 1

## Agent harness

A minimal agent loop on the Claude API (`claude-opus-5-5`). No tools yet: prompt in, streamed output out, conversation history kept between turns.

```bash
uv tool install --editable .       # installs the `qa_harness` command globally
export ANTHROPIC_API_KEY=...        # or `ant auth login`
qa_harness                          # opens a conversation (/reset, /exit, Ctrl-D)
qa_harness "first message"          # opens a conversation starting with that message
```

From Python:

```python
from harness import Agent
agent = Agent()                     # model, system, effort, max_tokens are configurable
print(agent.run("Hello"))
```
