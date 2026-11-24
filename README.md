# facm11-01-stochastic-shenanigans
FACM11 Stochastic Shenanigans, project 1

## Agent harness

A minimal agent loop on the Claude API (`claude-opus-5-5`). Prompt in, streamed output out, conversation history kept between turns. Tools come from optional [MCP integrations](#mcp-integrations).

```bash
uv tool install --editable .       # installs the `qa_harness` command globally
cp .env.example .env               # then put your key in .env
qa_harness                          # opens a conversation (/exit or Ctrl-D quits)
```

Run the unit tests (no API key or network needed):

```bash
uv run pytest
```

## MCP integrations

The harness is an MCP client. Each integration is one module in `harness/mcp/` that defines `server()` and returns an `MCPServer` (or `None` when unconfigured). Modules are discovered automatically, so adding one means adding one file. Tools reach the model namespaced as `<server>__<tool>`.

| Module | Server (default) | Enabled by (set in `.env`) | Launch override |
|---|---|---|---|
| `jira.py` | `uvx mcp-atlassian` | OAuth (`ATLASSIAN_OAUTH_*`) or API token (`JIRA_URL`, `JIRA_USERNAME`, `JIRA_API_TOKEN`); see the module docstring | `JIRA_MCP_COMMAND` |
| `discord.py` | `npx -y mcp-discord` | `DISCORD_TOKEN` | `DISCORD_MCP_COMMAND` |

## Demo target codebase

`demo/stochastic-store/` is a dummy storefront (Vite + Express, with unit, API, e2e and accessibility tests) for demoing the harness against. See its README.
