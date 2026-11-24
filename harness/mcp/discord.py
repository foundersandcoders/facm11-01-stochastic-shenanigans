"""Discord integration, via a Discord MCP server.

Enabled when DISCORD_TOKEN (a bot token) is set.
Override the launch command with DISCORD_MCP_COMMAND (default: "npx -y mcp-discord").
"""

import os
import shlex

from harness.mcp.base import MCPServer


def server():
    token = os.environ.get("DISCORD_TOKEN")
    if not token:
        return None
    command, *args = shlex.split(os.environ.get("DISCORD_MCP_COMMAND", "npx -y mcp-discord"))
    return MCPServer(name="discord", command=command, args=args, env={"DISCORD_TOKEN": token})
