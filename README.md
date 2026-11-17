# facm11-01-stochastic-shenanigans
FACM11 Stochastic Shenanigans, project 1

## Agent harness

A minimal agent loop on the Claude API (`claude-opus-5-5`). No tools yet: prompt in, streamed output out, conversation history kept between turns.

```bash
uv sync
export ANTHROPIC_API_KEY=...        # or `ant auth login`
uv run harness                      # interactive REPL (/reset, /exit)
uv run harness "one-shot prompt"    # single run
```

From Python:

```python
from harness import Agent
agent = Agent()                     # model, system, effort, max_tokens are configurable
print(agent.run("Hello"))
```
