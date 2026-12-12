"""Status lines, output modes and the theme/plain flags."""


from ui_helpers import rgb  # noqa: F401

from harness import __main__ as cli
from harness import ui


def test_status_has_no_escape_codes_when_not_a_terminal(capsys):
    ui.status("error", "boom")
    assert capsys.readouterr().err == "[error] boom\n"


def test_status_colours_the_tag_with_the_theme(tty, capsys):
    ui.status("error", "boom")
    err = capsys.readouterr().err
    assert f"\x1b[1;38;2;{rgb('error')}m[error]" in err  # bold + palette "error"
    assert "boom" in err


def test_unknown_tags_use_the_generic_tag_style(tty, capsys):
    ui.status("whatever", "x")
    assert f"\x1b[1;38;2;{rgb('accent')}m[whatever]" in capsys.readouterr().err  # bold accent


def test_plain_turns_colour_off_even_in_a_terminal(tty, capsys):
    ui.set_plain()
    ui.screen.console = ui.make_console(force_terminal=True)
    ui.status("error", "boom")
    assert capsys.readouterr().err == "[error] boom\n"


def test_no_color_env_drops_colour(monkeypatch, capsys):
    monkeypatch.setenv("NO_COLOR", "1")
    ui.screen.console = ui.make_console(force_terminal=True)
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


def test_plain_flag_is_accepted():
    assert cli.parse_args(["qa", "--plain"]).plain is True


def test_theme_flag_is_accepted():
    assert cli.parse_args(["qa", "--theme", "deep-blue"]).theme == "deep-blue"
