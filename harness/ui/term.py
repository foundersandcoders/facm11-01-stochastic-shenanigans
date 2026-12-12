"""Terminal I/O: the escape codes that set and restore window colours, painting the window,
clearing the screen, and writing to the terminal."""

import atexit
import os
import sys

from harness.ui import state

# OSC escape codes understood by xterm-compatible terminals (incl. Windows Terminal).
_SET_FG, _SET_BG, _SET_CURSOR = "\x1b]10;{}\x07", "\x1b]11;{}\x07", "\x1b]12;{}\x07"


_RESET_COLOURS = "\x1b]110\x07\x1b]111\x07\x1b]112\x07"


def terminal_codes(theme=None):
    """Escape codes that give the window the theme's background, text and
    cursor colours ("" if the theme leaves the terminal alone)."""
    colours = (theme or state.current_theme()).terminal
    codes = ""
    if "foreground" in colours:
        codes += _SET_FG.format(colours["foreground"])
    if "background" in colours:
        codes += _SET_BG.format(colours["background"])
    if "cursor" in colours:
        codes += _SET_CURSOR.format(colours["cursor"])
    return codes


RESET_TERMINAL = _RESET_COLOURS  # restores the terminal's own colours


def paint_terminal():
    """Give the window the theme's background and text colours, for an
    interactive session. Only when stdout and stderr are both terminals and
    styling is on; restored by restore_terminal() or at exit."""
    codes = terminal_codes()
    if state.screen.painted or not codes or state.is_plain() or not (_isatty(sys.stdout) and _isatty(sys.stderr)):
        return False
    _write_terminal(codes)
    state.screen.painted = True
    atexit.register(restore_terminal)
    state._rebuild()
    return True


def restore_terminal():
    if not state.screen.painted:
        return
    _write_terminal(_RESET_COLOURS)
    state.screen.painted = False
    state._rebuild()


def clear_screen():
    """Clear the screen and the scrollback, so a redraw replaces what was there."""
    if state.is_plain():
        return
    state.screen.console.file.write("\x1b[H\x1b[2J\x1b[3J")
    state.screen.console.file.flush()


def _isatty(stream):
    try:
        return stream.isatty()
    except (AttributeError, ValueError):
        return False


def _write_terminal(codes):
    if os.environ.get("TERM") == "dumb":
        return
    sys.stdout.write(codes)
    sys.stdout.flush()
