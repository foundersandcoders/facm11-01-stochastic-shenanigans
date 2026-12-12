"""The settings check (environment variables)."""

import re

import pytest
from ui_helpers import FULL_JIRA, REPO, TERM  # noqa: F401

from harness import __main__ as cli
from harness import (
    env_check,  # noqa: E402
    ui,
)


def test_settings_ok_with_the_api_key():
    report = env_check.check({"ANTHROPIC_API_KEY": "sk-ant-real"})
    assert report.ok
    assert report.missing_names == []
    assert report.incomplete == []


@pytest.mark.parametrize("value", [None, "", "   ", "sk-ant-..."])
def test_missing_or_example_api_key_blocks(value):
    env = {} if value is None else {"ANTHROPIC_API_KEY": value}
    report = env_check.check(env)
    assert not report.ok
    assert report.missing_names == ["ANTHROPIC_API_KEY"]


def test_half_configured_integration_is_reported_but_doesnt_block():
    report = env_check.check({"ANTHROPIC_API_KEY": "k", "JIRA_URL": "https://x", "JIRA_USERNAME": "me"})
    assert report.ok
    assert report.incomplete == [("Jira", "api-token", ["JIRA_API_TOKEN"])]


def test_complete_or_absent_integrations_are_quiet():
    assert env_check.check({"ANTHROPIC_API_KEY": "k", **FULL_JIRA}).incomplete == []
    assert env_check.check({"ANTHROPIC_API_KEY": "k"}).incomplete == []


def test_context7_is_an_optional_integration():
    """Context7 turns on when its key is set; without it the harness still starts."""
    assert env_check.INTEGRATIONS["Context7"] == {"api key": ("CONTEXT7_API_KEY",)}
    for env in ({"ANTHROPIC_API_KEY": "k"}, {"ANTHROPIC_API_KEY": "k", "CONTEXT7_API_KEY": "ctx7sk-real"}):
        report = env_check.check(env)
        assert report.ok
        assert report.incomplete == []


def test_jira_modes_come_from_the_jira_module():
    from harness.mcp.jira import AUTH_MODES

    assert env_check.INTEGRATIONS["Jira"] is AUTH_MODES


def test_every_variable_the_harness_reads_is_listed():
    """The constants cover every os.environ / getenv name used in harness/."""

    names = set()
    for path in (REPO / "harness").rglob("*.py"):
        names |= set(re.findall(r'environ(?:\.get)?\(?\[?"([A-Z_]+)"', path.read_text(encoding="utf-8")))
    known = set(env_check.REQUIRED) | set(env_check.OPTIONAL) | {
        key for modes in env_check.INTEGRATIONS.values() for keys in modes.values() for key in keys
    }
    system = {"TERM", "XDG_STATE_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "APPDATA", "NO_COLOR"}
    assert names - known - system == set()


def test_settings_box_lists_only_the_missing_names(tty, capsys):
    ui.show_env_problems(env_check.check({}))
    err = capsys.readouterr().err
    assert "Settings needed" in err
    assert "These environment variables are missing:" in err
    assert "ANTHROPIC_API_KEY" in err
    assert "Add them to your .env file (see .env.example)" in err
    assert "Ctrl+D" in err
    assert "qa_harness" in err
    assert "console.anthropic.com" not in err  # names only, no explanations


def test_interactive_missing_settings_show_the_box_and_wait(monkeypatch):
    calls = []
    from contextlib import contextmanager

    @contextmanager
    def fake_loading(enabled=True, **kwargs):
        yield lambda detail: calls.append(detail)

    monkeypatch.setattr(ui, "loading", fake_loading)
    monkeypatch.setattr(ui, "is_plain", lambda: False)
    monkeypatch.setattr(ui.state, "is_plain", lambda: False)
    monkeypatch.setattr(ui, "show_env_problems", lambda report: calls.append(("box", report.missing_names)))
    monkeypatch.setattr(ui, "wait_for_exit_key", lambda: calls.append("waited"))
    monkeypatch.setattr(cli, "start_tools", lambda args: pytest.fail("don't start tools without the settings"))
    monkeypatch.setattr(cli, "load_dotenv", lambda: None)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(SystemExit) as exit_:
        cli.main(["dev"])
    assert exit_.value.code == cli.EXIT_ERROR
    assert calls[:3] == ["Checking your settings", ("box", ["ANTHROPIC_API_KEY"]), "waited"]


def test_incomplete_integration_shows_in_the_session_box(tty, monkeypatch, capsys):
    monkeypatch.setenv("JIRA_URL", "https://x")
    monkeypatch.setenv("JIRA_USERNAME", "me")
    monkeypatch.delenv("JIRA_API_TOKEN", raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    monkeypatch.setattr(cli, "load_dotenv", lambda: None)
    monkeypatch.setattr(ui, "is_plain", lambda: False)
    monkeypatch.setattr(ui.state, "is_plain", lambda: False)
    monkeypatch.setattr(cli, "start_tools", lambda args: (None, None, None))
    monkeypatch.setattr(cli, "start_session", lambda *a, **k: ui.show_info())
    for modes in env_check.INTEGRATIONS.values():  # only the half-filled Jira api-token mode
        for keys in modes.values():
            for key in keys:
                if key not in ("JIRA_URL", "JIRA_USERNAME"):
                    monkeypatch.delenv(key, raising=False)
    cli.main(["dev"])
    err = capsys.readouterr().err
    assert "Jira" in err
    assert "not connected (missing JIRA_API_TOKEN)" in err
