"""Jira integration, via the `mcp-atlassian` server.

Enabled when JIRA_URL, JIRA_USERNAME and JIRA_API_TOKEN are set.
Override the launch command with JIRA_MCP_COMMAND (e.g. "uvx mcp-atlassian").
"""

import os
import shlex

from harness.mcp.base import MCPServer

REQUIRED = ("JIRA_URL", "JIRA_USERNAME", "JIRA_API_TOKEN")


def server():
    if not all(os.environ.get(key) for key in REQUIRED):
        return None
    command, *args = shlex.split(os.environ.get("JIRA_MCP_COMMAND", "uvx mcp-atlassian"))
    return MCPServer(
        name="jira",
        command=command,
        args=args,
        env={key: os.environ[key] for key in REQUIRED},
    )
