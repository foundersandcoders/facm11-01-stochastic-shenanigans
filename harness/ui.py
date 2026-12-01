"""Terminal styling for everything the harness says to the user (stderr).

Colours come from the active theme (harness/theme.py; default
harness/themes/deep-blue.yaml). All status lines go through `status()` so
styling is switched on or off in one place. Styling is off when stderr is not
a terminal, when NO_COLOR is set (both handled by Rich), or after
`set_plain()` (the --plain flag). The text is the same either way,
`[tag] message`, so logs and greps keep working.

`paint_terminal()` sets the whole window's background and text colour for an
interactive session; `restore_terminal()` (also run at exit) undoes it.

The model's reply is not styled here: it streams to stdout as plain text, so
pipes and --json output are never affected.
"""

import atexit
import json
import os
import sys

from rich.console import Console
from rich.panel import Panel
from rich.syntax import Syntax
from rich.text import Text

from harness import theme as themes

_theme = None  # active Theme; the default until use_theme() is called
_plain = False  # --plain
_painted = False  # paint_terminal() changed the window colours

# OSC escape codes understood by xterm-compatible terminals (incl. Windows Terminal).
_SET_FG, _SET_BG = "\x1b]10;{}\x07", "\x1b]11;{}\x07"
_RESET_COLOURS = "\x1b]110\x07\x1b]111\x07"


def current_theme():
    global _theme
    if _theme is None:
        _theme = themes.default()
    return _theme


def make_console(force_terminal=None):
    """A stderr console with the active theme. stderr=True makes Rich look up
    sys.stderr on every write, so redirection (and pytest's capsys) still works."""
    active = current_theme()
    return Console(
        stderr=True,
        highlight=False,
        emoji=False,
        theme=active.rich(),
        no_color=True if _plain else None,  # None keeps Rich's NO_COLOR handling
        color_system=None if _plain else "auto",  # --plain: no ANSI styling at all, not even bold
        force_terminal=force_terminal,
        style=active.styles.get("text") if _painted else None,
    )


console = make_console()


def use_theme(theme):
    global _theme, console
    _theme = theme
    console = make_console()


def set_plain(plain=True):
    """Turn colour and boxes off (or back on) for the rest of the run."""
    global _plain, console
    _plain = plain
    console = make_console()


def is_plain():
    return _plain or console.no_color or not console.is_terminal


def paint_terminal():
    """Give the window the theme's background and text colours, for an
    interactive session. Only when stdout and stderr are both terminals and
    styling is on; restored by restore_terminal() or at exit."""
    global _painted, console
    colours = current_theme().terminal
    if _painted or not colours or is_plain() or not (_isatty(sys.stdout) and _isatty(sys.stderr)):
        return False
    codes = ""
    if "foreground" in colours:
        codes += _SET_FG.format(colours["foreground"])
    if "background" in colours:
        codes += _SET_BG.format(colours["background"])
    _write_terminal(codes)
    _painted = True
    atexit.register(restore_terminal)
    console = make_console()
    return True


def restore_terminal():
    global _painted, console
    if not _painted:
        return
    _write_terminal(_RESET_COLOURS)
    _painted = False
    console = make_console()


def status(tag, message="", style=None):
    """Print `[tag] message`, with the tag coloured. Text is never parsed as
    Rich markup, so brackets in messages are safe."""
    styles = current_theme().styles
    name = f"status.{tag.split(':')[0]}"
    line = Text.assemble((f"[{tag}]", style or (name if name in styles else "status.tag")))
    if message:
        line.append(f" {message}", style="status.message")
    console.print(line, soft_wrap=True)  # never break long paths across lines


def blank():
    console.print()


def menu(title, options):
    """Numbered list of (key, label) pairs."""
    console.print(Text(title, style="picker.title"))
    for i, (key, label) in enumerate(options, 1):
        console.print(
            Text.assemble(f"  {i}. ", (f"{key:<4}", "picker.key"), (f" {label}", "picker.option"))
        )


def tool_call(name, arguments):
    """Show a tool call that needs approval: name plus its arguments as JSON."""
    body = json.dumps(arguments, indent=2, ensure_ascii=False)
    console.print()
    if is_plain():
        status("approve", name)
        console.print(body, markup=False, soft_wrap=True)
        return
    console.print(
        Panel(
            Syntax(body, "json", theme=current_theme().code_theme, background_color="default"),
            title=Text(f"approve: {name}", style="approval.title"),
            title_align="left",
            border_style="approval.border",
            expand=False,
        )
    )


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
