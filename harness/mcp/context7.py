"""Context7 docs, via the `@upstash/context7-mcp` server.

Enabled when CONTEXT7_API_KEY is set (free account: https://context7.com/dashboard).
The key reaches the server as an environment variable, never on the command line.
Override the launch command with CONTEXT7_MCP_COMMAND
(default: "npx -y @upstash/context7-mcp@4.9.9").

Both tools are read-only lookups, so they run without approval, and their results
are cached (harness/cache.py): the free tier allows 1,000 calls a month, then 20 a
day. Queries leave the machine, so never put ticket text in them (docs-lookup skill).
"""

import os
import shlex

from harness.mcp.base import MCPServer

DEFAULT_COMMAND = "npx -y @upstash/context7-mcp@4.9.9"
CACHE_DAYS = {"resolve-library-id": 30, "query-docs": 7}


def server():
    key = (os.environ.get("CONTEXT7_API_KEY") or "").strip()
    if not key:
        return None
    command, *args = shlex.split(os.environ.get("CONTEXT7_MCP_COMMAND") or DEFAULT_COMMAND)
    return MCPServer(
        name="context7",
        command=command,
        args=args,
        env={"CONTEXT7_API_KEY": key},
        cache=dict(CACHE_DAYS),
    )
