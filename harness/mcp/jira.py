"""Jira integration, via the `mcp-atlassian` server.

The first auth mode whose variables are all set wins:

1. OAuth, bring-your-own token: ATLASSIAN_OAUTH_CLOUD_ID, ATLASSIAN_OAUTH_ACCESS_TOKEN
   (you must refresh the token yourself)
2. OAuth 2.0 (3LO): ATLASSIAN_OAUTH_CLOUD_ID, _CLIENT_ID, _CLIENT_SECRET, _REDIRECT_URI, _SCOPE
   (run `uvx mcp-atlassian --oauth-setup` once first)
3. API token: JIRA_URL, JIRA_USERNAME, JIRA_API_TOKEN

JIRA_URL is passed through whenever it is set. Override the launch command with
JIRA_MCP_COMMAND (default: "uvx mcp-atlassian").
"""

import logging
import os
import shlex

from harness.mcp.base import MCPServer

log = logging.getLogger(__name__)

_OAUTH = "ATLASSIAN_OAUTH_"
AUTH_MODES = {
    "oauth-token": (_OAUTH + "CLOUD_ID", _OAUTH + "ACCESS_TOKEN"),
    "oauth": tuple(
        _OAUTH + k for k in ("CLOUD_ID", "CLIENT_ID", "CLIENT_SECRET", "REDIRECT_URI", "SCOPE")
    ),
    "api-token": ("JIRA_URL", "JIRA_USERNAME", "JIRA_API_TOKEN"),
}


def server():
    env = os.environ
    for required in AUTH_MODES.values():
        if all(env.get(key) for key in required):
            passthrough = set(required) | ({"JIRA_URL"} if env.get("JIRA_URL") else set())
            return _server({key: env[key] for key in passthrough})

    # Nothing complete. Stay quiet if nothing is set; otherwise say what is missing.
    for mode, required in AUTH_MODES.items():
        missing = [key for key in required if not env.get(key)]
        if 0 < len(missing) < len(required):
            log.warning("Jira %s auth incomplete, missing: %s", mode, ", ".join(missing))
    return None


def _server(env):
    command, *args = shlex.split(_command())
    return MCPServer(name="jira", command=command, args=args, env=env)


def _command():
    return os.environ.get("JIRA_MCP_COMMAND", "uvx mcp-atlassian")
