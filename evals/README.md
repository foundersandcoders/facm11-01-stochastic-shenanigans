# Agent evals (promptfoo)

Runs the harness on the demo tickets and checks its replies with deterministic assertions: every template section present, every AC mapped to a test, the £150.00 boundary and the `FREESHIP` interaction found, no tracker write without approval.

```bash
cd evals
npm install
npm run validate      # check the config (no model calls)
npm run evals         # run every test: costs money, each one runs the harness against the Claude API
npm run view          # browse the results locally
node --test assertions.test.js   # test the assertions themselves (free)
```

- No promptfoo account is needed; telemetry, sharing and remote generation are switched off in the npm scripts.
- `provider.py` (the default `EvalTarget`) runs `uv run qa_harness qa -p "<prompt>" --json` in `../demo`, so the agent sees the store and the tickets but not this folder, which holds the expected answers (`tests/*.yaml`).
- Results are never cached (`--no-cache`, and `QA_HARNESS_CACHE=off` for the harness): an eval must run the harness fresh.
- Needs `ANTHROPIC_API_KEY` in the harness's `.env`. Add a ticket: put it in `demo/tickets/`, then a `tests/<ticket>.yaml` with its request and expected findings.
