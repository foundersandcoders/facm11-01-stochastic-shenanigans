"""Window colours: painting and restoring the terminal."""


import pytest
from ui_helpers import PAL, TERM  # noqa: F401

from harness import __main__ as cli
from harness import theme as themes
from harness import (
    ui,
)


def test_paint_sets_and_restores_the_window_colours(terminal):
    assert ui.paint_terminal() is True
    assert terminal.getvalue() == f"\x1b]10;{TERM['foreground']}\x07\x1b]11;{TERM['background']}\x07\x1b]12;{TERM['cursor']}\x07"
    ui.restore_terminal()
    assert terminal.getvalue().endswith("\x1b]110\x07\x1b]111\x07\x1b]112\x07")


def test_painted_window_uses_the_theme_text_colour(terminal):
    ui.paint_terminal()
    assert ui.screen.console.style == PAL["text"]


def test_no_paint_when_not_a_terminal(capsys):
    assert ui.paint_terminal() is False
    assert "\x1b]" not in capsys.readouterr().out


def test_no_paint_with_plain(terminal):
    ui.set_plain()
    assert ui.paint_terminal() is False
    assert terminal.getvalue() == ""


def test_no_paint_when_the_theme_leaves_the_terminal_alone(terminal):
    ui.use_theme(themes.build({"terminal": None}, source="t.yaml"))
    ui.screen.console = ui.make_console(force_terminal=True)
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
