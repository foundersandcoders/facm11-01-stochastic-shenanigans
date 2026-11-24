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


def test_discover_skips_unconfigured_integrations(monkeypatch):
    for key in ("JIRA_URL", "JIRA_USERNAME", "JIRA_API_TOKEN", "DISCORD_TOKEN"):
        monkeypatch.delenv(key, raising=False)
    assert discover() == []
    assert mcp_pkg.build_toolbox() is None


def test_discover_finds_jira_and_discord_from_env(monkeypatch):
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
    for key in ("JIRA_URL", "JIRA_USERNAME", "JIRA_API_TOKEN", "DISCORD_TOKEN"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("JIRA_API_TOKEN", "tok")

    assert discover() == []
    assert "JIRA_URL, JIRA_USERNAME" in caplog.text
