# facm11-01-stochastic-shenanigans
FACM11 Stochastic Shenanigans, project 1

## Agent harness

A minimal agent loop on the Claude API (`claude-opus-5-5`). No tools yet: prompt in, streamed output out, conversation history kept between turns.

```bash
uv tool install --editable .       # installs the `qa_harness` command globally
cp .env.example .env               # then put your key in .env
qa_harness                          # opens a conversation (/exit or Ctrl-D quits)
```

Each session writes a trace to `traces/<timestamp>.jsonl` (gitignored), one line per turn: prompt, response content, stop reason, token usage, latency and API request ID.
