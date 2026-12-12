import os
import sys
from pathlib import Path

import pytest

import harness.mcp as mcp_pkg
from harness.mcp import MCPServer, MCPToolbox, discover
from harness.mcp.base import is_read_only

FAKE = str(Path(__file__).with_name("fake_mcp_server.py"))


@pytest.fixture
def toolbox(tmp_path):
    box = MCPToolbox(
        [
            MCPServer("fake", sys.executable, [FAKE]),
            MCPServer("missing", "definitely-not-a-real-binary"),
        ],
        log_dir=tmp_path,
    ).start()
    yield box
    box.close()


def test_server_stderr_goes_to_a_log_file_not_the_terminal(toolbox, capfd):
    toolbox.call("fake__boom", {})
    toolbox.close()  # flushes and stops the server

    assert "FAKE-SERVER-STDERR" not in capfd.readouterr().err
    log = toolbox.log_path("fake").read_text()
    assert "FAKE-SERVER-STDERR banner" in log
    assert "FAKE-SERVER-STDERR boom called" in log


def test_read_only_comes_from_annotations_or_is_assumed_false(toolbox):
    assert toolbox.is_read_only("fake__echo")  # readOnlyHint=True
    assert not toolbox.is_read_only("fake__boom")  # unannotated, no read verb
    assert not toolbox.is_read_only("nope__x")


@pytest.mark.parametrize(
    ("name", "read_only"),
    [
        ("jira_get_issue", True),
        ("jira_search", True),
        ("jira_batch_get_changelogs", True),
        ("jira_create_issue", False),
        ("jira_transition_issue", False),
        ("jira_add_comment", False),
        ("jira_download_attachments", False),
        ("get_or_create_thing", False),
        ("discord_send", False),
        ("mystery", False),
    ],
)
def test_unannotated_tools_are_classified_by_name(name, read_only):
    from mcp.types import Tool

    tool = Tool(name=name, input_schema={"type": "object"})
    assert is_read_only(tool) is read_only


def test_annotation_beats_the_name():
    from mcp.types import Tool, ToolAnnotations

    tool = Tool(
        name="get_and_reset",
        input_schema={"type": "object"},
        annotations=ToolAnnotations(read_only_hint=False),
    )
    assert is_read_only(tool) is False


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
    assert is_error
    assert "boom" in text


def test_unknown_tool_is_an_error(toolbox):
    assert toolbox.call("nope__x", {}) == ("Unknown tool: nope__x", True)


def clear_env(monkeypatch):
    for key in list(os.environ):
        if key.startswith(("JIRA_", "ATLASSIAN_", "DISCORD_", "CONTEXT7_")):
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
    assert "oauth auth incomplete" in caplog.text
    assert "ATLASSIAN_OAUTH_CLOUD_ID" in caplog.text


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
    assert "service-account auth failed" in caplog.text
    assert "JIRA_URL" in caplog.text


# --- Context7 (never started here: no real calls, no quota spent) ---------------

def test_context7_is_off_without_a_key(monkeypatch):
    clear_env(monkeypatch)
    monkeypatch.setenv("CONTEXT7_API_KEY", "   ")
    assert discover() == []


def test_context7_gets_its_key_by_env_not_argv_and_declares_its_cache(monkeypatch):
    clear_env(monkeypatch)
    monkeypatch.setenv("CONTEXT7_API_KEY", "ctx7sk-secret")
    [server] = discover()
    assert server.name == "context7"
    assert (server.command, server.args) == ("npx", ["-y", "@upstash/context7-mcp@4.9.9"])
    assert server.env == {"CONTEXT7_API_KEY": "ctx7sk-secret"}
    assert "ctx7sk-secret" not in " ".join(server.args)
    assert server.cache == {"resolve-library-id": 30, "query-docs": 7}


def test_context7_command_can_be_overridden(monkeypatch):
    clear_env(monkeypatch)
    monkeypatch.setenv("CONTEXT7_API_KEY", "k")
    monkeypatch.setenv("CONTEXT7_MCP_COMMAND", "node local/context7.js")
    [server] = discover()
    assert (server.command, server.args) == ("node", ["local/context7.js"])


def test_jira_lists_the_docs_for_its_apis(monkeypatch):
    clear_env(monkeypatch)
    monkeypatch.setenv("JIRA_URL", "https://x.atlassian.net")
    monkeypatch.setenv("JIRA_USERNAME", "me@example.com")
    monkeypatch.setenv("JIRA_API_TOKEN", "tok")
    [server] = discover()
    assert "/websites/developer_atlassian_cloud_jira_platform_rest_v3" in server.docs


def test_a_cacheable_mcp_tool_is_answered_from_the_cache_the_second_time(tmp_path):
    """End to end over a real stdio server: the second identical call never reaches it."""
    from harness.cache import CachedText, CachedTools, DiskCache, tool_policy

    servers = [MCPServer("fake", sys.executable, [FAKE], cache={"echo": 7})]
    box = MCPToolbox(servers, log_dir=tmp_path).start()
    try:
        calls = []

        class Counting:
            def definitions(self):
                return box.definitions()

            def call(self, name, arguments):
                calls.append(name)
                return box.call(name, arguments)

        tools = CachedTools(Counting(), DiskCache(tmp_path / "cache"), tool_policy(box.servers))
        assert tools.call("fake__echo", {"text": "hi"}) == ("echo:hi", False)
        text, is_error = tools.call("fake__echo", {"text": "hi"})
        assert (text, is_error) == ("echo:hi", False)
        assert isinstance(text, CachedText)
        assert calls == ["fake__echo"]
    finally:
        box.close()
