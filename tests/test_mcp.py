import os
import sys
from pathlib import Path

import pytest

import harness.mcp as mcp_pkg
from harness.mcp import MCPServer, MCPToolbox, discover

FAKE = str(Path(__file__).with_name("fake_mcp_server.py"))


@pytest.fixture
def toolbox():
    box = MCPToolbox(
        [
            MCPServer("fake", sys.executable, [FAKE]),
            MCPServer("missing", "definitely-not-a-real-binary"),
        ]
    ).start()
    yield box
    box.close()


def test_lists_tools_in_claude_format_namespaced_by_server(toolbox):
    names = {t["name"] for t in toolbox.definitions()}
    assert names == {"fake__echo", "fake__boom"}
    echo = next(t for t in toolbox.definitions() if t["name"] == "fake__echo")
    assert echo["description"] == "Echo the text back."
    assert echo["input_schema"]["properties"]["text"]["type"] == "string"


def test_calls_a_tool(toolbox):
    assert toolbox.call("fake__echo", {"text": "hi"}) == ("echo:hi", False)


def test_tool_failure_is_reported_not_raised(toolbox):
    text, is_error = toolbox.call("fake__boom", {})
    assert is_error and "boom" in text


def test_unknown_tool_is_an_error(toolbox):
    assert toolbox.call("nope__x", {}) == ("Unknown tool: nope__x", True)


def clear_env(monkeypatch):
    for key in list(os.environ):
        if key.startswith(("JIRA_", "ATLASSIAN_", "DISCORD_")):
            monkeypatch.delenv(key)


def test_discover_skips_unconfigured_integrations(monkeypatch):
    clear_env(monkeypatch)
    assert discover() == []
    assert mcp_pkg.build_toolbox() is None


def test_discover_finds_jira_and_discord_from_env(monkeypatch):
    clear_env(monkeypatch)
    monkeypatch.setenv("JIRA_URL", "https://x.atlassian.net")
    monkeypatch.setenv("JIRA_USERNAME", "me@example.com")
    monkeypatch.setenv("JIRA_API_TOKEN", "tok")
    monkeypatch.setenv("DISCORD_TOKEN", "dtok")
    monkeypatch.setenv("DISCORD_MCP_COMMAND", "node server.js")

    servers = {s.name: s for s in discover()}

    assert set(servers) == {"jira", "discord"}
    assert servers["jira"].command == "uvx"
    assert servers["jira"].env["JIRA_API_TOKEN"] == "tok"
    assert (servers["discord"].command, servers["discord"].args) == ("node", ["server.js"])


def test_partial_jira_config_warns_naming_what_is_missing(monkeypatch, caplog):
    clear_env(monkeypatch)
    monkeypatch.setenv("JIRA_API_TOKEN", "tok")

    assert discover() == []
    assert "JIRA_URL, JIRA_USERNAME" in caplog.text


def test_jira_oauth_token_needs_no_username_or_api_token(monkeypatch):
    clear_env(monkeypatch)
    monkeypatch.setenv("ATLASSIAN_OAUTH_CLOUD_ID", "cloud")
    monkeypatch.setenv("ATLASSIAN_OAUTH_ACCESS_TOKEN", "at")

    (jira,) = discover()

    assert jira.env == {
        "ATLASSIAN_OAUTH_CLOUD_ID": "cloud",
        "ATLASSIAN_OAUTH_ACCESS_TOKEN": "at",
    }


def test_jira_oauth_3lo_passes_client_settings_and_optional_url(monkeypatch):
    clear_env(monkeypatch)
    for key in ("CLOUD_ID", "CLIENT_ID", "CLIENT_SECRET", "REDIRECT_URI", "SCOPE"):
        monkeypatch.setenv(f"ATLASSIAN_OAUTH_{key}", key.lower())
    monkeypatch.setenv("JIRA_URL", "https://x.atlassian.net")

    (jira,) = discover()

    assert jira.env["ATLASSIAN_OAUTH_CLIENT_SECRET"] == "client_secret"
    assert jira.env["JIRA_URL"] == "https://x.atlassian.net"
    assert "JIRA_API_TOKEN" not in jira.env


def test_incomplete_oauth_warns_naming_what_is_missing(monkeypatch, caplog):
    clear_env(monkeypatch)
    monkeypatch.setenv("ATLASSIAN_OAUTH_CLIENT_ID", "id")

    assert discover() == []
    assert "oauth auth incomplete" in caplog.text and "ATLASSIAN_OAUTH_CLOUD_ID" in caplog.text


def test_jira_service_account_exchanges_credentials_for_a_token(monkeypatch):
    import harness.mcp.jira as jira_mod

    clear_env(monkeypatch)
    monkeypatch.setenv("ATLASSIAN_SERVICE_CLIENT_ID", "cid")
    monkeypatch.setenv("ATLASSIAN_SERVICE_CLIENT_SECRET", "secret")
    monkeypatch.setenv("JIRA_URL", "https://x.atlassian.net")
    posted = []
    monkeypatch.setattr(
        jira_mod, "_post_json", lambda url, payload: posted.append((url, payload)) or {"access_token": "AT"}
    )
    monkeypatch.setattr(jira_mod, "_cloud_id", lambda url: "cloud-123")

    (jira,) = discover()

    assert posted == [
        (
            "https://auth.atlassian.com/oauth/token",
            {"grant_type": "client_credentials", "client_id": "cid", "client_secret": "secret"},
        )
    ]
    assert jira.env["ATLASSIAN_OAUTH_ACCESS_TOKEN"] == "AT"
    assert jira.env["ATLASSIAN_OAUTH_CLOUD_ID"] == "cloud-123"
    assert "ATLASSIAN_SERVICE_CLIENT_SECRET" not in jira.env  # secret stays out of the child


def test_jira_service_account_failure_is_a_warning_not_a_crash(monkeypatch, caplog):
    import harness.mcp.jira as jira_mod

    clear_env(monkeypatch)
    monkeypatch.setenv("ATLASSIAN_SERVICE_CLIENT_ID", "cid")
    monkeypatch.setenv("ATLASSIAN_SERVICE_CLIENT_SECRET", "secret")

    assert discover() == []  # no cloud id and no JIRA_URL
    assert "service-account auth failed" in caplog.text and "JIRA_URL" in caplog.text
