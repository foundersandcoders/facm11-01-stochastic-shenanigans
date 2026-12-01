import pytest

from harness import __main__ as cli
from harness import theme as themes
from harness import ui


@pytest.fixture(autouse=True)
def reset_ui(monkeypatch):
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.delenv("TERM", raising=False)
    yield
    ui._plain = ui._painted = False
    ui.use_theme(themes.default())


@pytest.fixture
def tty(monkeypatch):
    """Pretend stderr is a colour terminal."""
    monkeypatch.setattr(ui, "console", ui.make_console(force_terminal=True))


class Stdout:
    """What the harness wrote to stdout so far (pytest's capsys)."""

    def __init__(self, capsys):
        self._capsys, self._seen = capsys, ""

    def getvalue(self):
        self._seen += self._capsys.readouterr().out
        return self._seen


@pytest.fixture
def terminal(monkeypatch, capsys):
    """Pretend stdout and stderr are both terminals. (Patching sys.stdout itself
    doesn't work: pytest's capture swaps it back between setup and the test.)"""
    monkeypatch.setattr(ui, "_isatty", lambda stream: True)
    monkeypatch.setattr(ui, "console", ui.make_console(force_terminal=True))
    return Stdout(capsys)


def test_status_has_no_escape_codes_when_not_a_terminal(capsys):
    ui.status("error", "boom")
    assert capsys.readouterr().err == "[error] boom\n"


def test_status_colours_the_tag_with_the_theme(tty, capsys):
    ui.status("error", "boom")
    err = capsys.readouterr().err
    assert "\x1b[1;38;2;255;122;122m[error]" in err  # bold + palette "error" (#ff7a7a)
    assert "boom" in err


def test_unknown_tags_use_the_generic_tag_style(tty, capsys):
    ui.status("whatever", "x")
    assert "\x1b[1;38;2;95;215;255m[whatever]" in capsys.readouterr().err  # bold accent


def test_plain_turns_colour_off_even_in_a_terminal(tty, capsys):
    ui.set_plain()
    ui.console = ui.make_console(force_terminal=True)
    ui.status("error", "boom")
    assert capsys.readouterr().err == "[error] boom\n"


def test_no_color_env_drops_colour(monkeypatch, capsys):
    monkeypatch.setenv("NO_COLOR", "1")
    ui.console = ui.make_console(force_terminal=True)
    ui.status("error", "boom")
    err = capsys.readouterr().err
    assert "38;" not in err and "[error]" in err and "boom" in err  # bold may stay: no-color.org allows it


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


def test_theme_flag_is_accepted():
    assert cli.parse_args(["qa", "--theme", "deep-blue"]).theme == "deep-blue"


# --- window colours ---------------------------------------------------------


def test_paint_sets_and_restores_the_window_colours(terminal):
    assert ui.paint_terminal() is True
    assert terminal.getvalue() == "\x1b]10;#a9d6ff\x07\x1b]11;#0a1f44\x07"
    ui.restore_terminal()
    assert terminal.getvalue().endswith("\x1b]110\x07\x1b]111\x07")


def test_painted_window_uses_the_theme_text_colour(terminal):
    ui.paint_terminal()
    assert ui.console.style == "#a9d6ff"


def test_no_paint_when_not_a_terminal(capsys):
    assert ui.paint_terminal() is False
    assert "\x1b]" not in capsys.readouterr().out


def test_no_paint_with_plain(terminal):
    ui.set_plain()
    assert ui.paint_terminal() is False
    assert terminal.getvalue() == ""


def test_no_paint_when_the_theme_leaves_the_terminal_alone(terminal):
    ui.use_theme(themes.build({"terminal": None}, source="t.yaml"))
    ui.console = ui.make_console(force_terminal=True)
    assert ui.paint_terminal() is False


def test_restore_does_nothing_if_never_painted(terminal):
    ui.restore_terminal()
    assert terminal.getvalue() == ""


def test_theme_from_dotenv_is_applied(monkeypatch, tmp_path):
    """QA_HARNESS_THEME may come from .env, so the theme is loaded after load_dotenv()."""
    theme_file = tmp_path / "t.yaml"
    theme_file.write_text("styles:\n  status.tag: green\n", encoding="utf-8")
    monkeypatch.delenv(themes.ENV_VAR, raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(cli, "load_dotenv", lambda: monkeypatch.setenv(themes.ENV_VAR, str(theme_file)))
    with pytest.raises(SystemExit):  # stops at the missing API key, after the theme is set
        cli.main(["qa"])
    assert ui.current_theme().styles["status.tag"] == "green"
