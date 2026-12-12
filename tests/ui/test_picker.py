"""The role picker, key decoding and the theme switcher."""


import pytest
from ui_helpers import OPTIONS, keys, rgb  # noqa: F401

from harness import __main__ as cli
from harness import theme as themes
from harness import (
    ui,
)


@pytest.mark.parametrize(
    ("pressed", "chosen"),
    [
        (["enter"], "qa"),
        (["down", "enter"], "dev"),
        (["down", "down", "enter"], "qa"),  # wraps around
        (["up", "enter"], "dev"),
        (["2"], "dev"),
        (["9", "1"], "qa"),  # out-of-range digits are ignored
        (["", "enter"], "qa"),  # unknown keys are ignored
        (["cancel"], None),
    ],
)
def test_picker_keys(tty, no_raw_mode, pressed, chosen):
    assert ui.pick(OPTIONS, read=keys(*pressed)) == chosen


def test_picker_shows_a_box_with_a_blinking_pointer(tty, no_raw_mode, capsys):
    ui.pick(OPTIONS, read=keys("enter"))
    err = capsys.readouterr().err
    assert "What is your role?" in err
    assert "❯" in err
    assert f"\x1b[1;5;38;2;{rgb('pointer')}m❯" in err


@pytest.mark.parametrize(
    ("raw", "key"),
    [("\x1b[A", "up"), ("\x1bOB", "down"), ("k", "up"), ("j", "down"), ("\r", "enter"), ("\n", "enter"),
     ("\x1b", "cancel"), ("\x03", "cancel"), ("\x04", "cancel"), ("2", "2"), ("x", ""), ("12", "")],
)
def test_decode_key(raw, key):
    assert ui.decode_key(raw) == key


@pytest.mark.parametrize(
    ("first", "second", "key"),
    [("\xe0", "H", "up"), ("\xe0", "P", "down"), ("\x00", "H", "up"), ("\xe0", "K", "left"), ("\xe0", "M", "right"),
     ("\r", "", "enter"), ("\x03", "", "cancel"), ("\x1b", "", "cancel"), ("1", "", "1")],
)
def test_decode_windows_key(first, second, key):
    assert ui.decode_windows_key(first, second) == key


def test_no_picker_when_plain_or_not_a_keyboard(monkeypatch):
    assert ui.can_pick() is False  # pytest: stderr and stdin aren't terminals


def test_choose_persona_uses_the_picker_when_possible(monkeypatch):
    monkeypatch.setattr(ui, "can_pick", lambda: True)
    monkeypatch.setattr(ui, "pick", lambda options, header_path=None, **kw: options[1][0])
    assert cli.choose_persona("/workspace") == "dev"


@pytest.mark.parametrize(("raw", "key"), [("\x1b[C", "right"), ("\x1b[D", "left"), ("l", "right"), ("h", "left")])
def test_decode_left_right(raw, key):
    assert ui.decode_key(raw) == key


def test_picker_shows_the_theme_row(tty, no_raw_mode, capsys):
    ui.pick(OPTIONS, read=keys("enter"), theme_names=["sandstorm", "deep-blue"])
    err = capsys.readouterr().err
    assert "Theme" in err
    assert "◀" in err
    assert "sandstorm" in err
    assert "▶" in err
    assert "←/→ theme" in err


def test_switching_previews_and_saves_the_theme(tty, no_raw_mode):
    assert ui.pick(OPTIONS, read=keys("right", "enter"), theme_names=["sandstorm", "deep-blue"]) == "qa"
    assert ui.current_theme().name == "deep-blue"  # in use straight away
    assert themes.selected_theme() == "deep-blue"  # and remembered for next time
    assert themes.load().name == "deep-blue"  # the next start (and the terminal hook) use it


def test_cancelling_goes_back_to_the_starting_theme(tty, no_raw_mode):
    assert ui.pick(OPTIONS, read=keys("right", "cancel"), theme_names=["sandstorm", "deep-blue"]) is None
    assert ui.current_theme().name == "sandstorm"
    assert themes.selected_theme() is None


def test_switching_recolours_a_painted_window(terminal, no_raw_mode):
    ui.paint_terminal()
    terminal.getvalue()
    ui.pick(OPTIONS, read=keys("left", "enter"), theme_names=["sandstorm", "deep-blue"])
    assert "\x1b]11;#0a1f44\x07" in terminal.getvalue()  # deep-blue's window colour sent at once


def test_without_theme_names_there_is_no_theme_row(tty, no_raw_mode, capsys):
    ui.pick(OPTIONS, read=keys("right", "enter"))
    err = capsys.readouterr().err
    assert "◀" not in err
    assert ui.current_theme().name == "sandstorm"


def test_theme_flag_hides_the_switcher(monkeypatch):
    seen = []
    monkeypatch.setattr(ui, "can_pick", lambda: True)
    monkeypatch.setattr(ui, "pick", lambda options, header_path=None, theme_names=None: seen.append(theme_names) or "qa")
    monkeypatch.setattr(cli, "_theme_flag", False)
    cli.choose_persona("/w")
    monkeypatch.setattr(cli, "_theme_flag", True)
    cli.choose_persona("/w")
    assert seen == [["sandstorm", "deep-blue"], None]
