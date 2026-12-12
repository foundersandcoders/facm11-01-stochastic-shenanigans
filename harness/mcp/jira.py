"""Jira integration, via the `mcp-atlassian` server.

The first auth mode whose variables are all set wins:

1. OAuth, bring-your-own token: ATLASSIAN_OAUTH_CLOUD_ID, ATLASSIAN_OAUTH_ACCESS_TOKEN
   (you must refresh the token yourself)
2. Service account (OAuth client credentials): ATLASSIAN_SERVICE_CLIENT_ID,
   ATLASSIAN_SERVICE_CLIENT_SECRET, plus ATLASSIAN_OAUTH_CLOUD_ID or JIRA_URL (the cloud
   ID is looked up from the site URL). The harness exchanges these for a short-lived
   access token at startup (valid ~60 minutes) and hands it to the server.
3. OAuth 2.0 (3LO): ATLASSIAN_OAUTH_CLOUD_ID, _CLIENT_ID, _CLIENT_SECRET, _REDIRECT_URI, _SCOPE
   (run `uvx mcp-atlassian --oauth-setup` once first)
4. API token: JIRA_URL, JIRA_USERNAME, JIRA_API_TOKEN

JIRA_URL is passed through whenever it is set. Override the launch command with
JIRA_MCP_COMMAND (default: "uvx mcp-atlassian").
"""

import json
import logging
import os
import shlex
import urllib.request

from harness.mcp.base import MCPServer

log = logging.getLogger(__name__)

# Context7 ids for the Jira APIs behind this server (MCPServer.docs).
DOCS = ("/websites/developer_atlassian_cloud_jira_platform_rest_v3", "/websites/atlassian_jira-software")

_OAUTH = "ATLASSIAN_OAUTH_"
AUTH_MODES = {
    "oauth-token": (_OAUTH + "CLOUD_ID", _OAUTH + "ACCESS_TOKEN"),
    "service-account": ("ATLASSIAN_SERVICE_CLIENT_ID", "ATLASSIAN_SERVICE_CLIENT_SECRET"),
    "oauth": tuple(
        _OAUTH + k for k in ("CLOUD_ID", "CLIENT_ID", "CLIENT_SECRET", "REDIRECT_URI", "SCOPE")
    ),
    "api-token": ("JIRA_URL", "JIRA_USERNAME", "JIRA_API_TOKEN"),
}


def server():
    env = os.environ
    for mode, required in AUTH_MODES.items():
        if all(env.get(key) for key in required):
            if mode == "service-account":
                return _service_account_server()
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
    return MCPServer(name="jira", command=command, args=args, env=env, docs=list(DOCS))


def _command():
    return os.environ.get("JIRA_MCP_COMMAND", "uvx mcp-atlassian")


TOKEN_URL = "https://auth.atlassian.com/oauth/token"


def _service_account_server():
    """Exchange the service account's client credentials for an access token."""
    env = os.environ
    try:
        cloud_id = env.get("ATLASSIAN_OAUTH_CLOUD_ID") or _cloud_id(env.get("JIRA_URL"))
        token = _fetch_token(
            env["ATLASSIAN_SERVICE_CLIENT_ID"], env["ATLASSIAN_SERVICE_CLIENT_SECRET"]
        )
    except Exception as exc:  # network, bad credentials, unknown site...
        log.warning("Jira service-account auth failed: %s", exc)
        return None
    return _server(
        {"ATLASSIAN_OAUTH_CLOUD_ID": cloud_id, "ATLASSIAN_OAUTH_ACCESS_TOKEN": token}
        | ({"JIRA_URL": env["JIRA_URL"]} if env.get("JIRA_URL") else {})
    )


def _post_json(url, payload):
    request = urllib.request.Request(
        url, json.dumps(payload).encode(), {"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.load(response)


def _fetch_token(client_id, client_secret):
    return _post_json(
        TOKEN_URL,
        {"grant_type": "client_credentials", "client_id": client_id, "client_secret": client_secret},
    )["access_token"]


def _cloud_id(site_url):
    if not site_url:
        raise ValueError("set ATLASSIAN_OAUTH_CLOUD_ID or JIRA_URL")
    url = site_url.rstrip("/") + "/_edge/tenant_info"
    with urllib.request.urlopen(url, timeout=15) as response:
        return json.load(response)["cloudId"]
