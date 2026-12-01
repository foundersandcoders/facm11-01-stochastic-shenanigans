import pytest
from rich.console import Console

from harness import __main__ as cli
from harness import ui


@pytest.fixture(autouse=True)
def reset_console():
    yield
    ui.console = Console(stderr=True, highlight=False)


@pytest.fixture
def tty(monkeypatch):
    """Pretend stderr is a colour terminal."""
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setattr(ui, "console", Console(stderr=True, highlight=False, force_terminal=True, color_system="standard"))


def test_status_has_no_escape_codes_when_not_a_terminal(capsys):
    ui.status("error", "boom")
    assert capsys.readouterr().err == "[error] boom\n"


def test_status_colours_the_tag_in_a_terminal(tty, capsys):
    ui.status("error", "boom")
    err = capsys.readouterr().err
    assert "\x1b[" in err and "[error]" in err and "boom" in err


def test_plain_turns_colour_off_even_in_a_terminal(tty, capsys):
    ui.set_plain()
    ui.console._force_terminal = True
    ui.status("error", "boom")
    assert capsys.readouterr().err == "[error] boom\n"


def test_brackets_in_messages_are_not_rich_markup(tty, capsys):
    ui.status("skills", "available: ['bold', '/red']")
    assert "available: ['bold', '/red']" in capsys.readouterr().err


def test_long_status_lines_are_not_wrapped(capsys):
    path = "/very/long/" + "x" * 200
    ui.status("files", f"root: {path}")
    assert capsys.readouterr().err == f"[files] root: {path}\n"


def test_tool_call_shows_a_panel_in_a_terminal(tty, capsys):
    ui.tool_call("jira__create", {"key": "A-1"})
    err = capsys.readouterr().err
    assert "approve: jira__create" in err and "A-1" in err and "╭" in err


def test_plain_flag_is_accepted():
    assert cli.parse_args(["qa", "--plain"]).plain is True
