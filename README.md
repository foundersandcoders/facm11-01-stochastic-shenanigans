# facm11-01-stochastic-shenanigans
FACM11 Stochastic Shenanigans, project 1

## Agent harness

A minimal agent loop on the Claude API (`claude-opus-5-5`). No tools yet: prompt in, streamed output out, conversation history kept between turns.

```bash
uv tool install --editable .       # installs the `qa_harness` command globally
cp .env.example .env               # then put your key in .env
qa_harness                          # opens a conversation (/exit or Ctrl-D quits)
```

Run the unit tests (no API key or network needed):

```bash
uv run pytest
```


## Demo target codebase

`demo/stochastic-store/` is a dummy storefront (Vite + Express, with unit, API, e2e and accessibility tests) for demoing the harness against. See its README.
