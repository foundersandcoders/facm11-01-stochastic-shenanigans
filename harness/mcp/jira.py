"""Jira integration, via the `mcp-atlassian` server.

Enabled when JIRA_URL, JIRA_USERNAME and JIRA_API_TOKEN are set.
Override the launch command with JIRA_MCP_COMMAND (e.g. "uvx mcp-atlassian").
"""

import logging
import os
import shlex

from harness.mcp.base import MCPServer

log = logging.getLogger(__name__)

REQUIRED = ("JIRA_URL", "JIRA_USERNAME", "JIRA_API_TOKEN")


def server():
    missing = [key for key in REQUIRED if not os.environ.get(key)]
    if len(missing) == len(REQUIRED):
        return None  # not configured at all: stay quiet
    if missing:
        log.warning("Jira disabled, missing: %s", ", ".join(missing))
        return None
    command, *args = shlex.split(os.environ.get("JIRA_MCP_COMMAND", "uvx mcp-atlassian"))
    return MCPServer(
        name="jira",
        command=command,
        args=args,
        env={key: os.environ[key] for key in REQUIRED},
    )
