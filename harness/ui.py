"""Everything the harness shows the user in the terminal.

Colours, symbols and wording come from the active theme (harness/theme.py;
default harness/themes/sandstorm.yaml). Design: docs/specs/stos-11-cli-theme.md.

Two modes:
- styled: stderr is a terminal, styling is on. Welcome panel, arrow-key
  persona picker, prompt hint, Markdown answers with a spinner, approval box.
- plain: --plain, NO_COLOR-free pipes, CI, tests. Exactly the old text output:
  `[tag] message` lines, numbered menu, `> ` prompt, streamed text, JSON approvals.

Status lines go to stderr; the agent's answer goes to stdout and is only
rendered as Markdown when stdout is a terminal, so pipes and --json never change.
"""

import atexit
import json
import os
import re
import sys
import time
from contextlib import contextmanager

from rich import box as rich_box
from rich.align import Align
from rich.console import Console, Group
from rich.live import Live
from rich.markdown import Markdown, TableElement
from rich.panel import Panel
from rich.control import ControlType
from rich.measure import Measurement
from rich.segment import Segment
from rich.style import Style
from rich.spinner import Spinner
from rich.syntax import Syntax
from rich.table import Table
from rich.text import Text

from harness import theme as themes
from harness.describe import describe

try:  # line editing for input(): arrow keys, Home/End, and ↑/↓ for earlier prompts
    import readline
except ImportError:  # e.g. Python on Windows without pyreadline3
    readline = None

class Screen:
    """Everything the UI shares while the harness runs: the active theme, the
    output modes, what is on screen, and the two consoles. One instance,
    `screen`; tests patch its attributes."""

    def __init__(self):
        self.theme = None  # active Theme; the default until use_theme() is called
        self.plain = False  # --plain
        self.verbose = False  # --verbose: technical rows in the welcome panel
        self.painted = False  # paint_terminal() changed the window colours
        self.info = []  # (label, value) rows waiting for show_info()
        self.reply = None  # the Reply being shown, if any
        self.kept = []  # rows about the whole session (tools), shown again after every /use
        self.header = None  # (profile, path) waiting for show_info()
        self.last_view = None  # (header, rows) last shown, to redraw it after a cancelled /use
        self.frame = False  # the shell drew the first loading frame (alternate screen) before we started
        self.loading_since = None  # wall-clock time the loading screen first appeared
        self.history = None  # prompt_toolkit history of your requests, for ↑/↓
        self.console = None  # stderr: status, menus, approvals (set below, once the theme helpers exist)
        self.out = None  # stdout: the agent's answer


screen = Screen()


# OSC escape codes understood by xterm-compatible terminals (incl. Windows Terminal).
_SET_FG, _SET_BG, _SET_CURSOR = "\x1b]10;{}\x07", "\x1b]11;{}\x07", "\x1b]12;{}\x07"
_RESET_COLOURS = "\x1b]110\x07\x1b]111\x07\x1b]112\x07"


# --- consoles and theme -----------------------------------------------------


def current_theme():
    if screen.theme is None:
        screen.theme = themes.default()
    return screen.theme


def make_console(force_terminal=None, stderr=True):
    """A console with the active theme. Rich looks up sys.stderr / sys.stdout on
    every write, so redirection (and pytest's capsys) still works."""
    active = current_theme()
    return Console(
        stderr=stderr,
        highlight=False,
        emoji=False,
        theme=active.rich(),
        no_color=True if screen.plain else None,  # None keeps Rich's NO_COLOR handling
        color_system=None if screen.plain else "auto",  # --plain: no ANSI styling at all, not even bold
        force_terminal=force_terminal,
        style=active.styles.get("text") if screen.painted else None,
    )


screen.console = make_console()  # stderr: status, menus, approvals
screen.out = make_console(stderr=False)  # stdout: the agent's answer


def _rebuild():
    screen.console = make_console()
    screen.out = make_console(stderr=False)


def use_theme(theme):
    screen.theme = theme
    _rebuild()


def set_plain(plain=True):
    """Turn colour and boxes off (or back on) for the rest of the run."""
    screen.plain = plain
    _rebuild()


def set_verbose(verbose=True):
    screen.verbose = verbose


def is_plain():
    return screen.plain or screen.console.no_color or not screen.console.is_terminal


def _text(key, default=""):
    return current_theme().text.get(key, default)


def wording(key, default="", **values):
    """A piece of wording from the theme's `text:` section, with {placeholders}
    filled from `values`. Never raises for a theme typo: an unknown placeholder
    is left as typed, and text with stray braces is shown unchanged."""
    text = str(_text(key, default))
    if not values:
        return text

    class Keep(dict):
        def __missing__(self, name):
            return "{" + name + "}"

    try:
        return text.format_map(Keep(values))
    except (ValueError, IndexError, AttributeError):  # e.g. "50% {done" or "{0}"
        return text


def _symbol(key, default):
    return current_theme().symbols.get(key, default)


# --- window colours ---------------------------------------------------------


def terminal_codes(theme=None):
    """Escape codes that give the window the theme's background, text and
    cursor colours ("" if the theme leaves the terminal alone)."""
    colours = (theme or current_theme()).terminal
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
    if screen.painted or not codes or is_plain() or not (_isatty(sys.stdout) and _isatty(sys.stderr)):
        return False
    _write_terminal(codes)
    screen.painted = True
    atexit.register(restore_terminal)
    _rebuild()
    return True


def restore_terminal():
    if not screen.painted:
        return
    _write_terminal(_RESET_COLOURS)
    screen.painted = False
    _rebuild()


# --- status lines and the welcome panel --------------------------------------


def status(tag, message="", style=None):
    """Print `[tag] message`, with the tag coloured. Text is never parsed as
    Rich markup, so brackets in messages are safe."""
    leave_terminal_frame()  # e.g. an error before the loading screen took over
    styles = current_theme().styles
    name = f"status.{tag.split(':')[0]}"
    line = Text.assemble((f"[{tag}]", style or (name if name in styles else "status.tag")))
    if message:
        line.append(f" {message}", style="status.message")
    screen.console.print(line, soft_wrap=True)  # never break long paths across lines




def info(tag, message, label, value, technical=False, keep=False):
    """Session information. Plain: printed now as `[tag] message` (skipped if
    message is None). Styled: a row in the next Session box (technical rows
    only with --verbose). keep=True rows describe the whole session rather
    than the persona, so every later Session box shows them too."""
    if is_plain():
        if message is not None:
            status(tag, message)
        return
    if technical and not screen.verbose:
        return
    (screen.kept if keep else screen.info).append((label, value))


class Boxed:
    """A box whose title has its own small box (white border, rounded top
    corners, no background) joined on top of it, flush with the left edge.
    The two share the box's top edge, so there's no gap or double line:

        ╭─────────╮
        │ Session │
        ├─────────┴──────────┐
        │ ...                │
        ╰────────────────────╯

    The main box's shape comes from the theme's `box:`; colours from
    box.tab / box.label (box.tab.danger / box.label.danger for risky actions)."""

    def __init__(self, content, title="", border="box.border", label="box.label",
                 tab="box.tab", padding=(1, 2)):
        self.title = title
        self.border = border
        self.label_style = label
        self.tab_style = tab
        self.panel = Panel(
            content, box=current_theme().box, border_style=border, expand=False, padding=padding
        )

    def __rich_console__(self, console, options):
        if not self.title:
            yield self.panel
            return
        label = f" {self.title} "
        inner = Text(label).cell_len
        needed = inner + 5  # title box, then room before the right edge
        width = console.measure(self.panel, options=options).maximum
        if width < needed:
            self.panel.width, self.panel.expand = min(needed, options.max_width), True
            width = self.panel.width
        box = self.panel.box
        rest = max(0, width - inner - 3)
        yield Text(f"╭{'─' * inner}╮", style=self.tab_style)
        yield Text.assemble(("│", self.tab_style), (label, self.label_style), ("│", self.tab_style))
        # The box's top edge, shared with the title box: ├─────┴──────┐
        yield Text.assemble(
            ("├", self.tab_style), ("─" * inner, self.tab_style), ("┴", self.tab_style),
            (box.top * rest + box.top_right, self.border),
        )
        lines = console.render_lines(self.panel, options.update(width=width, height=None), pad=False)
        for line in lines[1:]:  # the rest of the box, below its own top edge
            yield from line
            yield Segment.line()




def set_header(profile, path):
    """The header bar printed by the next show_info(): QA Harness: <profile> | Path: <path>."""
    screen.header = (profile, str(path))


class HeaderBar:
    """One row of header text with a thin underline as its bottom border. The
    underline sits at the bottom of the text's own row (no gap) and is as thin
    as the boxes' lines. Its colour is set with the underline-colour escape
    code (SGR 58), so it can differ from the white text; terminals without it
    draw the same thin underline in the text colour."""

    def __init__(self, spans, border_style="header.border"):
        self.spans = spans  # [(text, style name), ...]
        self.border_style = border_style

    def __rich_console__(self, console, options):
        colour_code = ""
        if console.color_system and not console.no_color:
            colour = console.get_style(self.border_style).color
            if colour is not None:
                r, g, b = colour.get_truecolor()
                colour_code = f"\x1b[58;2;{r};{g};{b}m"
        underline = Style(underline=True)
        for text, style in self.spans:
            if colour_code:  # Rich resets all attributes after each piece of text, so set it each time
                yield Segment(colour_code, None, [(ControlType.BELL,)])
            yield Segment(text, console.get_style(style) + underline)
        yield Segment.line()

    def __rich_measure__(self, console, options):
        width = sum(Text(text).cell_len for text, _ in self.spans)
        return Measurement(width, width)


def header_bar(profile, path, width):
    """The header: a full-width row of white text on the window's own
    background, with a thin bottom border (an underline) in the boxes' border
    blue, flush against the text:

         QA Harness: Software Engineering            Path: /workspace
         ‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾ (underline)

    Title on the left, path on the right (shortened from the left if it
    doesn't fit). Before a profile is chosen (profile None) the left side is
    just the title."""
    title = _text("header_title", "QA Harness")
    left = f" {title}: {profile} " if profile else f" {title} "
    label = f"{_text('header_path', 'Path')}: "
    room = width - len(left) - len(label) - 2
    shown = path if len(path) <= room else ("…" + path[-(room - 1):] if room > 1 else "")
    right = f"{label}{shown} "
    gap = max(1, width - len(left) - len(right))
    spans, used = [], 0
    for text, style in ((left, "header.title"), (" " * gap, "header"), (right, "header.path")):
        text = text[: max(0, width - used)]
        used += len(text)
        if text:
            spans.append((text, style))
    return HeaderBar(spans)


def clear_screen():
    """Clear the screen and the scrollback, so a redraw replaces what was there."""
    if is_plain():
        return
    screen.console.file.write("\x1b[H\x1b[2J\x1b[3J")
    screen.console.file.flush()


def show_header(path, profile=None):
    """Clear the screen and put the header bar at the top, e.g. above the
    persona picker before a profile is chosen. Styled mode only."""
    if is_plain():
        return
    clear_screen()
    screen.console.print(header_bar(profile, str(path), screen.console.size.width))
    screen.console.print()


def show_info():
    """Clear the terminal (screen and scrollback) and draw the header bar and
    the waiting info rows as one box. Used at start and after a /use switch,
    so the old banner and info box never stay on screen."""
    rows, screen.info[:] = screen.kept + screen.info, []
    pending, screen.header = screen.header, None
    if is_plain():
        return
    screen.last_view = (pending, rows)
    if pending:
        clear_screen()
        screen.console.print(header_bar(*pending, screen.console.size.width))
        screen.console.print()
    if not rows:
        return
    table = Table.grid(padding=(0, 3))
    for label, value in rows:
        table.add_row(Text(label, style="welcome.label"), Text(str(value), style="welcome.value"))
    screen.console.print(Boxed(table, _text("welcome_title", "Session"), border="banner.border"))


def redraw_last_view():
    """Draw the last header and info box again (e.g. after the /use picker was cancelled)."""
    if screen.last_view is None:
        return
    header, rows = screen.last_view
    screen.header = header
    screen.info[:] = rows[len(screen.kept):]  # show_info adds the kept rows itself
    show_info()


def blank():
    screen.console.print()


def note(key, default):
    """A short themed line of wording (styled mode only), e.g. after a decline."""
    if not is_plain():
        screen.console.print(Text(_text(key, default), style="note"))


# --- loading screen -----------------------------------------------------------

LOADING_MIN_SECONDS = 2.0  # shown at least this long, so a fast start doesn't just flash the screen
LOGGING_OFF_MIN_SECONDS = 1.5  # leaving: long enough to read, short enough not to feel slow
LOADING_SINCE_ENV = "QA_HARNESS_LOADING_SINCE"  # set by scripts/terminal-theme.sh: it drew the frame


def adopt_terminal_frame():
    """Called first thing by qa_harness. If the terminal hook already drew the
    loading screen, carry on from it: the 2-second minimum counts from when the
    terminal opened. The variable is removed so commands we run don't see it."""
    since = os.environ.pop(LOADING_SINCE_ENV, None)
    if since is None:
        return
    screen.frame = True
    try:
        screen.loading_since = float(since)
    except ValueError:
        screen.loading_since = None


def leave_terminal_frame():
    """Leave the shell's loading frame (if any) so output isn't drawn over it."""
    if screen.frame:
        screen.frame = False
        _write_terminal("\x1b[?1049l\x1b[?25h")  # main screen, cursor back on


def loading_lines(theme=None):
    """The first loading frame as styled text for the shell hook to draw before
    Python is up: [(width, ansi_text), ...] for the message line and the detail
    line, matching loading_screen("Connecting to your tools") exactly."""
    theme = theme or current_theme()
    from io import StringIO

    from rich.spinner import SPINNERS

    out = Console(file=StringIO(), force_terminal=True, color_system="truecolor", theme=theme.rich(), width=500)
    texts = [
        Text.assemble(
            (SPINNERS[theme.spinner]["frames"][0], "spinner"), " ",
            (f" {theme.text.get('loading', 'Loading QA Harness...')}", "loading.text"),
        ),
        Text(theme.text.get("loading_tools", "Connecting to your tools"), style="loading.detail"),
    ]
    lines = []
    for text in texts:
        with out.capture() as captured:
            out.print(text, end="")
        lines.append((text.cell_len, captured.get()))
    return lines


def loading_screen(detail="", height=None, message=None):
    """The loading screen: spinner + a message ("Loading QA Harness..." by
    default; "Logging off..." when leaving) and a detail line, centred
    horizontally, and vertically within `height` rows (the terminal's height).
    The height must be passed explicitly: Rich's full-screen Live doesn't hand
    it down, so vertical="middle" alone would stay at the top."""
    theme = current_theme()
    message = Text(f" {message or _text('loading', 'Loading QA Harness...')}", style="loading.text")
    lines = [Align.center(Spinner(theme.spinner, text=message, style="spinner"))]
    if detail:
        lines += [Text(""), Align.center(Text(detail, style="loading.detail"))]
    return Align.center(Group(*lines), vertical="middle", height=height)


@contextmanager
def loading(enabled=True, message=None, min_seconds=LOADING_MIN_SECONDS):
    """Show the loading screen full-screen while the body runs, with `message`
    (theme wording; "Loading QA Harness..." by default) for at least
    `min_seconds`. Yields a function that changes the detail line. Uses the
    terminal's alternate screen, so it disappears cleanly afterwards; it
    re-centres when the window is resized. Off (a no-op) when plain, when
    stdout or stderr isn't a terminal, or when enabled is False (one-shot runs)."""
    if not enabled or is_plain() or not (_isatty(sys.stdout) and _isatty(sys.stderr)):
        leave_terminal_frame()
        yield lambda detail: None
        return
    state = {"detail": ""}
    started = screen.loading_since or time.time()  # from when the terminal opened, if the hook drew it
    screen.loading_since = None  # only the first loading screen counts from the terminal opening
    screen.frame = False  # Live takes over the alternate screen, and leaves it on exit
    with Live(
        console=screen.console, screen=True, transient=True, refresh_per_second=12,
        # console.size is read on every refresh, so resizing the window re-centres it
        get_renderable=lambda: loading_screen(state["detail"], height=screen.console.size.height, message=message),
    ) as live:
        live.refresh()  # draw straight away (Live skips the first draw with get_renderable)
        yield lambda detail: (state.update(detail=detail), live.refresh())
        time.sleep(max(0.0, min_seconds - (time.time() - started)))


def logging_off(enabled=True):
    """The loading screen for leaving: "Logging off..." while the tools close."""
    return loading(
        enabled=enabled, message=_text("logging_off", "Logging off..."), min_seconds=LOGGING_OFF_MIN_SECONDS,
    )


# --- persona picker -----------------------------------------------------------


def menu(title, options):
    """Numbered list of (key, label) pairs (plain mode and fallback)."""
    screen.console.print(Text(title, style="picker.title"))
    for i, (key, label) in enumerate(options, 1):
        screen.console.print(
            Text.assemble(f"  {i}. ", (f"{key:<4}", "picker.key"), (f" {label}", "picker.option"))
        )


def can_pick():
    """Whether the arrow-key picker works here: styled output, a real keyboard,
    and a way to read single keys (msvcrt on Windows, termios elsewhere). Git
    Bash/mintty has no console stdin, so it gets the numbered menu instead."""
    if is_plain() or not _isatty(sys.stdin):
        return False
    try:
        if os.name == "nt":
            import msvcrt  # noqa: F401
        else:
            import termios  # noqa: F401
    except ImportError:
        return False
    return True


def preview_theme(theme):
    """Switch the theme while a live screen (the picker) is showing: its console
    can't be replaced mid-draw, so push the new styles onto it, and recolour
    the window if the harness painted it."""
    screen.theme = theme
    screen.console.push_theme(theme.rich())
    if screen.painted:
        screen.console.style = theme.styles.get("text")
        _write_terminal(terminal_codes(theme))


def pick(options, title=None, hint=None, read=None, header_path=None, theme_names=None):
    """Arrow-key choice from (key, label) pairs in a box. Returns the key, or
    None if cancelled (Esc, Ctrl-C, Ctrl-D). `read` returns one key name and is
    replaceable for tests.

    With header_path, the picker is a full screen with the header bar on top
    (no profile yet). It is redrawn several times a second from the current
    terminal size, so it adapts when the window is resized.

    With theme_names, a "Theme ◀ name ▶" row lets ←/→ switch theme, previewed
    live. Enter keeps and saves it; cancelling goes back to the starting one."""
    title = title or _text("picker_title", "What is your role?")
    default_hint = "↑/↓ role · ←/→ theme · Enter to choose" if theme_names else "↑/↓ to move · Enter to choose"
    hint = hint or _text("picker_theme_hint" if theme_names else "picker_hint", default_hint)
    pointer = _symbol("pointer", "❯")
    index = 0
    start_theme = current_theme()
    theme_index = theme_names.index(start_theme.name) if theme_names and start_theme.name in theme_names else 0

    def render():
        table = Table.grid(padding=(0, 2))
        for i, (key, label) in enumerate(options):
            chosen = i == index
            table.add_row(
                Text(pointer, style="picker.pointer") if chosen else Text(" " * len(pointer)),
                Text(label, style="picker.selected" if chosen else "picker.option"),
                Text(key, style="picker.key"),
            )
        rows = [table]
        if theme_names:
            rows += [Text(""), Text.assemble(
                (f"{_text('picker_theme_label', 'Theme')}  ", "picker.key"), ("◀ ", "picker.key"),
                (theme_names[theme_index], "picker.selected"), (" ▶", "picker.key"),
            )]
        box = Boxed(
            Group(*rows, Text(""), Text(hint, style="picker.hint")),  # inside, so never cut off
            title, border="picker.border",
        )
        if header_path is None:
            return box
        return Group(header_bar(None, str(header_path), screen.console.size.width), Text(""), box)

    full_screen = header_path is not None
    with _single_keys() as keys:
        read = read or keys
        with Live(
            get_renderable=render, console=screen.console, transient=True, screen=full_screen,
            auto_refresh=full_screen, refresh_per_second=8,  # full screen: follows window resizes
        ) as live:
            live.refresh()  # draw straight away (Live skips the first draw with get_renderable)
            while True:
                key = read()
                if key == "enter":
                    choice = options[index][0]
                    break
                if key == "cancel":
                    choice = None
                    break
                if key in ("left", "right") and theme_names:
                    theme_index = (theme_index + (1 if key == "right" else -1)) % len(theme_names)
                    preview_theme(themes.load(selected=theme_names[theme_index]))
                elif key == "up":
                    index = (index - 1) % len(options)
                elif key == "down":
                    index = (index + 1) % len(options)
                elif key.isdigit() and 1 <= int(key) <= len(options):
                    choice = options[int(key) - 1][0]
                    break
                live.refresh()
    if theme_names and current_theme().name != start_theme.name:
        if choice is None:  # cancelled: back to the theme you started with
            use_theme(start_theme)
            if screen.painted:
                _write_terminal(terminal_codes(start_theme))
        else:
            themes.save_selected_theme(current_theme().name)
            use_theme(current_theme())  # fresh consoles with the new theme
    return choice


def decode_key(data):
    """Raw key bytes (as str) -> "up", "down", "enter", "cancel", a digit, or ""."""
    keys = {
        "\x1b[A": "up", "\x1bOA": "up", "k": "up",
        "\x1b[B": "down", "\x1bOB": "down", "j": "down",
        "\x1b[C": "right", "\x1bOC": "right", "l": "right",
        "\x1b[D": "left", "\x1bOD": "left", "h": "left",
        "\r": "enter", "\n": "enter", "\r\n": "enter",
        "\x1b": "cancel", "\x03": "cancel", "\x04": "cancel", "q": "cancel",
    }
    if data in keys:
        return keys[data]
    return data if data.isdigit() and len(data) == 1 else ""


def split_keys(data):
    """Raw input that may hold several keys -> one string per key, e.g.
    "\x1b[B\r" -> ["\x1b[B", "\r"]. Arrow keys are 3-character escape
    sequences; a lone Esc stays one key."""
    keys, i = [], 0
    while i < len(data):
        if data[i] == "\x1b" and data[i + 1:i + 2] in ("[", "O") and i + 2 < len(data):
            keys.append(data[i:i + 3])
            i += 3
        elif data[i:i + 2] == "\r\n":
            keys.append("\r")
            i += 2
        else:
            keys.append(data[i])
            i += 1
    return keys


def decode_windows_key(first, second=""):
    """msvcrt.getwch() result(s) -> key name. Arrows are "\\xe0" or "\\x00" + "H"/"P"."""
    if first in ("\x00", "\xe0"):
        return {"H": "up", "P": "down", "K": "left", "M": "right"}.get(second, "")
    return decode_key(first)


@contextmanager
def _single_keys():
    """Yield a function that waits for one key and returns its name."""
    if os.name == "nt":
        import msvcrt

        def read():
            first = msvcrt.getwch()
            return decode_windows_key(first, msvcrt.getwch() if first in ("\x00", "\xe0") else "")

        yield read
        return

    import termios
    import tty

    fd = sys.stdin.fileno()
    saved = termios.tcgetattr(fd)
    pending = []  # keys that arrived together (fast typing, a laggy SSH link)

    def read():
        if not pending:
            try:
                pending.extend(split_keys(os.read(fd, 64).decode(errors="ignore")))
            except KeyboardInterrupt:
                return "cancel"
        return decode_key(pending.pop(0)) if pending else ""

    try:
        tty.setcbreak(fd)
        yield read
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, saved)


# --- prompt -------------------------------------------------------------------


def styled_input(prompt, history=True):
    """input() with a coloured prompt that line editing understands. The prompt
    is passed to input() itself (not printed first), with its colour codes
    marked as zero-width (\\001 ... \\002), so readline knows where typing
    starts: arrow keys, Home/End and history recall don't garble the line."""
    with screen.console.capture() as captured:
        screen.console.print(prompt, end="")
    text = captured.get()
    if readline is not None:
        text = re.sub(r"(\x1b\[[0-9;]*m)", "\x01\\1\x02", text)
    answer = input(text)
    if not history and readline is not None and answer.strip():
        # y/n answers shouldn't come back with ↑: that's for earlier requests
        length = readline.get_current_history_length()
        if length and readline.get_history_item(length) == answer:
            readline.remove_history_item(length - 1)
    return answer


INPUT_MIN_WIDTH = 60  # the input box: at least this wide, at most BUBBLE_WIDTH of the window


def input_box_width(total):
    """As wide as the tip header needs, at least INPUT_MIN_WIDTH, at most the
    bubbles' share of the window (and never wider than the window)."""
    hint = _text("prompt_hint")
    header = Text(f" {_symbol('tip_icon', '💡')} {hint} ").cell_len + 2 if hint else 0
    widest = max(INPUT_MIN_WIDTH, int(total * BUBBLE_WIDTH))
    return min(total, max(INPUT_MIN_WIDTH, min(header, widest)))


def input_box(width):
    """The input box: the tip as a header row, a dividing line, the row you
    type in (only its right border is drawn; the prompt draws the left), and
    the bottom edge. Returns the lines above the input row, the input row, and
    the lines below it."""
    box = current_theme().box
    inner = width - 2
    border = "input.border"
    above = [Text.assemble((box.top_left + box.top * inner + box.top_right, border))]
    hint = _text("prompt_hint")
    if hint:
        tip = Text.assemble(" ", (_symbol("tip_icon", "💡"), "tip.label"), " ", (hint, "tip.text"))
        tip.truncate(inner - 1)
        tip.pad_right(inner - tip.cell_len)
        above += [
            Text.assemble((box.mid_left, border), tip, (box.mid_right, border)),
            Text.assemble((box.head_row_left + box.head_row_horizontal * inner + box.head_row_right, border)),
        ]
    row = Text.assemble(" " * (width - 1), (box.mid_right, border))
    below = [Text.assemble((box.bottom_left + box.bottom * inner + box.bottom_right, border))]
    return above, row, below


def pt_style(names):
    """Theme style name(s) -> a prompt_toolkit style string, so the input box
    (drawn by prompt_toolkit) uses the same theme as everything else."""
    style = Style()
    for name in (names if isinstance(names, (list, tuple)) else [names]):
        if name:
            style += Style.parse(current_theme().styles.get(name, name))
    parts = []
    if style.color is not None:
        parts.append(f"fg:{style.color.get_truecolor().hex}")
    if style.bgcolor is not None:
        parts.append(f"bg:{style.bgcolor.get_truecolor().hex}")
    parts += [flag for flag in ("bold", "italic", "underline") if getattr(style, flag)]
    return " ".join(parts)


def pt_fragments(text):
    """A Rich Text (with theme style names) -> prompt_toolkit formatted text."""
    cuts = sorted({0, len(text.plain)} | {p for span in text.spans for p in (span.start, span.end)})
    fragments = []
    for start, end in zip(cuts, cuts[1:]):
        names = [text.style] + [s.style for s in text.spans if s.start <= start and s.end >= end]
        fragments.append((pt_style([n for n in names if isinstance(n, str)]), text.plain[start:end]))
    return fragments


def word_wrap_padding(text, width, cwidth=None):
    """Where to add display-only spaces so `text`, wrapped at `width` columns,
    breaks between words: {index in text: spaces to add before it}. A word
    that wouldn't fit (keeping one column for the space after it) moves to the
    next line; a word longer than a whole line is split. So no word is cut in
    two when it could fit, and no line starts with a space."""
    if cwidth is None:
        from prompt_toolkit.utils import get_cwidth as cwidth
    padding, column = {}, 0
    for match in re.finditer(r"\S+|\s", text):
        token = match.group()
        size = sum(cwidth(ch) for ch in token)
        if not token.isspace() and column and column + size > width - 1 and size <= width - 1:
            padding[match.start()] = width - column
            column = 0
        column += size
        while width and column >= width:
            column -= width
    return padding


def _word_wrap_processor(width):
    """A prompt_toolkit processor that applies word_wrap_padding to the typing
    area, mapping cursor positions across the added spaces."""
    from prompt_toolkit.formatted_text.utils import fragment_list_to_text
    from prompt_toolkit.layout.processors import Processor, Transformation

    class WordWrap(Processor):
        def apply_transformation(self, ti):
            text = fragment_list_to_text(ti.fragments)
            padding = word_wrap_padding(text, width)
            if not padding:
                return Transformation(ti.fragments)
            fragments, index = [], 0
            for fragment in ti.fragments:
                style, chunk = fragment[0], fragment[1]
                for ch in chunk:
                    if index in padding:
                        fragments.append((style, " " * padding[index]))
                    fragments.append((style, ch))
                    index += 1
            starts = sorted(padding)

            def to_display(i):
                return i + sum(padding[s] for s in starts if s <= i)

            def to_source(d):
                i = 0
                while i < len(text) and to_display(i + 1) <= d:
                    i += 1
                return min(i, len(text)) if d < to_display(len(text)) else len(text)

            return Transformation(fragments, source_to_display=to_display, display_to_source=to_source)

    return WordWrap()




def input_app(width, input=None, output=None):
    """The input box as a small inline prompt_toolkit app: the top edge, the tip
    header and divider, the typing area between the side borders (it wraps at
    the box's inner edge and the box grows), and the bottom edge. Enter returns
    the text; Ctrl-D on an empty line raises EOFError; Ctrl-C KeyboardInterrupt.
    What it drew is erased when it finishes."""
    from prompt_toolkit.application import Application
    from prompt_toolkit.buffer import Buffer
    from prompt_toolkit.history import InMemoryHistory
    from prompt_toolkit.key_binding import KeyBindings, merge_key_bindings
    from prompt_toolkit.key_binding.defaults import load_key_bindings
    from prompt_toolkit.layout import HSplit, Layout, VSplit, Window
    from prompt_toolkit.layout.controls import BufferControl, FormattedTextControl

    if screen.history is None:
        screen.history = InMemoryHistory()
    above, _row, below = input_box(width)
    box = current_theme().box
    border = pt_style("input.border")
    buffer = Buffer(history=screen.history, multiline=False)
    label = Text(f"{_symbol('prompt', '>')} ", style="prompt.label")
    first = pt_fragments(label)
    indent = [("", " " * label.cell_len)]

    def prefix(line, wrap_count):
        return first if line == 0 and wrap_count == 0 else indent

    def line(text):
        return Window(FormattedTextControl(pt_fragments(text)), height=1, width=width, dont_extend_width=True)

    text_width = width - 4 - label.cell_len  # columns for your text on each line
    typing = Window(
        BufferControl(buffer=buffer, input_processors=[_word_wrap_processor(text_width)]),
        wrap_lines=True, get_line_prefix=prefix, width=width - 4, dont_extend_height=True,
    )
    row = VSplit([
        Window(char=box.mid_left, width=1, style=border), Window(char=" ", width=1), typing,
        Window(char=" ", width=1), Window(char=box.mid_right, width=1, style=border),
    ])
    keys = KeyBindings()

    @keys.add("enter")
    def _send(event):
        buffer.append_to_history()
        event.app.exit(result=buffer.text)

    @keys.add("c-d")
    def _eof(event):
        if buffer.text:
            buffer.delete()
        else:
            event.app.exit(exception=EOFError())

    @keys.add("c-c")
    def _interrupt(event):
        event.app.exit(exception=KeyboardInterrupt())

    return Application(
        layout=Layout(HSplit([Window(height=1)] + [line(t) for t in above] + [row] + [line(t) for t in below]),
                      focused_element=typing),
        key_bindings=merge_key_bindings([load_key_bindings(), keys]),
        full_screen=False, erase_when_done=True, input=input, output=output,
    )


def read_in_box():
    """Run the input box and return what was typed."""
    return input_app(input_box_width(screen.console.size.width)).run()


def ask_prompt():
    """Wait for the user's next request in the input box: the tip as a header,
    a dividing line, then the area you type in, which wraps inside the box.
    Raises EOFError / KeyboardInterrupt like input()."""
    if is_plain():
        return input("\n> ")
    return read_in_box()


def show_user_message(text):
    """Replace the input box with the message in a chat bubble on the left,
    titled "You". Styled mode only."""
    if is_plain():
        return
    width = screen.console.size.width  # the input box has already erased itself
    screen.console.print()
    screen.console.print(Panel(
        Text(text, style="bubble.user.text"),
        box=current_theme().box,
        title=Text(" ".join(p for p in (_symbol("bubble_user_icon", "💬"), _text("bubble_user", "You")) if p),
                   style="bubble.user.title"), title_align="left",
        border_style="bubble.user.border", padding=(0, 1), expand=False,
        width=min(Text(text).cell_len + 4, max(30, int(width * BUBBLE_WIDTH))),
    ))


# --- answers and the spinner --------------------------------------------------


class _ReplyTable(TableElement):
    """Tables in the agent's replies: the theme's box shape with column
    dividers and a line under the header, so columns are easy to tell apart.
    Colours: markdown.table.border, markdown.table.header."""

    def __rich_console__(self, console, options):
        table = Table(
            box=current_theme().box, border_style="markdown.table.border",
            header_style="markdown.table.header", show_edge=True, padding=(0, 1),
        )
        if self.header is not None and self.header.row is not None:
            for column in self.header.row.cells:
                table.add_column(column.content.copy())
        if self.body is not None:
            for row in self.body.rows:
                table.add_row(*[cell.content for cell in row.cells])
        yield table


class ReplyMarkdown(Markdown):
    """Markdown for the agent's replies, with themed tables."""

    elements = {**Markdown.elements, "table_open": _ReplyTable}


def separate_tables(text):
    """Put a blank line between a table and a line written straight under it.
    In Markdown that line would otherwise become another table row, so the
    paragraph after a table ends up inside it. Code blocks are left alone."""
    out, in_code, previous_is_table = [], False, False
    for line in text.split("\n"):
        stripped = line.strip()
        if stripped.startswith(("```", "~~~")):
            in_code = not in_code
        is_table = not in_code and stripped.startswith("|")
        if previous_is_table and not is_table and stripped and not in_code:
            out.append("")
        out.append(line)
        previous_is_table = is_table
    return "\n".join(out)


class _LastLines:
    """Render something and keep only its last `count` lines. The live preview
    of a streaming answer must stay shorter than the window: if it's taller,
    the terminal scrolls and the preview can't erase itself, so text shows up
    twice. Rendered lines are what count (a table row can wrap onto several)."""

    def __init__(self, renderable, count):
        self.renderable = renderable
        self.count = max(1, count)

    def __rich_console__(self, console, options):
        lines = console.render_lines(self.renderable, options.update(height=None), pad=False)
        for line in lines[-self.count:]:
            yield from line
            yield Segment.line()


def split_finished_blocks(text):
    """Split streamed Markdown into (finished, in_progress). A block (paragraph,
    list, table, ...) is finished once a blank line follows it, except inside
    a code block, which can contain blank lines of its own."""
    cut, in_code, position = 0, False, 0
    lines = text.split("\n")
    for index, line in enumerate(lines[:-1]):  # the last line may still be growing
        position += len(line) + 1
        if line.strip().startswith(("```", "~~~")):
            in_code = not in_code
        elif not in_code and not line.strip() and index > 0 and lines[index - 1].strip():
            cut = position  # just after a blank line that ends a block
    return text[:cut], text[cut:]


class _Trimmed:
    """Render something without blank lines at its start or end. Rich adds one
    before a list or table that starts a piece of Markdown; trimming keeps the
    spacing between blocks at exactly one line, live and printed alike."""

    def __init__(self, renderable):
        self.renderable = renderable

    def __rich_console__(self, console, options):
        lines = console.render_lines(self.renderable, options.update(height=None), pad=False)
        blank = [not "".join(segment.text for segment in line).strip() for line in lines]
        start = next((i for i, b in enumerate(blank) if not b), len(lines))
        end = len(lines) - next((i for i, b in enumerate(reversed(blank)) if not b), len(lines))
        for line in lines[start:end]:
            yield from line
            yield Segment.line()


BUBBLE_WIDTH = 0.8  # chat bubbles: share of the window width


class BubbleFrame:
    """Geometry and borders of one chat bubble, fixed when it opens."""

    def __init__(self, title, align="right", border="bubble.agent.border", title_style="bubble.agent.title"):
        total = screen.out.size.width
        self.width = max(30, min(total, int(total * BUBBLE_WIDTH)))
        self.indent = total - self.width if align == "right" else 0
        self.title = title
        self.border = border
        self.title_style = title_style
        self.box = current_theme().box

    def top(self):
        label = f" {self.title} "
        rest = max(0, self.width - 3 - Text(label).cell_len)
        return Text.assemble(
            " " * self.indent, (self.box.top_left + self.box.top, self.border), (label, self.title_style),
            (self.box.top * rest + self.box.top_right, self.border),
        )

    def bottom(self):
        return Text.assemble(
            " " * self.indent,
            (self.box.bottom_left + self.box.bottom * (self.width - 2) + self.box.bottom_right, self.border),
        )

    def rows(self, renderable):
        return _BubbleRows(renderable, self)

    def blank(self):
        return _BubbleRows(Text(""), self)


class _BubbleRows:
    """Something rendered inside a bubble's side borders: │ content │."""

    def __init__(self, renderable, frame):
        self.renderable = renderable
        self.frame = frame

    def __rich_console__(self, console, options):
        frame = self.frame
        inner = frame.width - 4
        border = console.get_style(frame.border)
        lines = console.render_lines(self.renderable, options.update(width=inner, height=None), pad=True)
        for line in lines:
            if frame.indent:
                yield Segment(" " * frame.indent)
            yield Segment(frame.box.mid_left + " ", border)
            yield from line
            yield Segment(" " + frame.box.mid_right, border)
            yield Segment.line()


class Reply:
    """Shows one agent turn without anything jumping:

    - finished blocks (paragraphs, lists, tables) are printed for good as soon
      as they're complete, and never redrawn;
    - only the block being written is live, below what's already printed;
    - the live view has the same layout as the final print, so finishing a
      block doesn't move it.

    With a title, the turn sits in a chat bubble on the right: its top edge is
    printed with the first content, blocks print inside its side borders, the
    live view adds a temporary bottom edge, and the real bottom edge prints at
    the end. An approval mid-reply closes the bubble; the reply continues in a
    "(continued)" bubble.

    A spinner shows until text arrives and while tools run. When stdout isn't a
    terminal (or with --plain) it streams plain text exactly as before and the
    spinner calls do nothing."""

    def __init__(self, title=None):
        self.styled = not is_plain() and screen.out.is_terminal
        self.title = title
        self._buffer = ""  # text not printed for good yet (the block being written)
        self._live = None
        self._wrote = False
        self._frame = None  # the open bubble, if any
        self._has_block = False  # something printed in the open bubble already
        self._continued = False

    def __enter__(self):
        screen.reply = self
        self.thinking()
        return self

    def __exit__(self, *exc):
        self._flush()
        self._stop()
        self._close()
        screen.reply = None
        if not self.styled and self._wrote:
            print()
        return False

    def write(self, text):
        self._wrote = True
        if not self.styled:
            print(text, end="", flush=True)
            return
        self._buffer += text
        finished, self._buffer = split_finished_blocks(self._buffer)
        if finished.strip():
            self._print(finished)
        if self._buffer.strip():
            self._show(self._live_view(_LastLines(self._markdown(self._buffer), screen.out.size.height - 5)))

    def thinking(self):
        self.working(_text("thinking", "Thinking…"))

    def working(self, label):
        if not self.styled:
            return
        self._flush()
        theme = current_theme()
        self._show(self._live_view(Spinner(theme.spinner, text=Text(f" {label}", style="spinner.text"), style="spinner")))

    def pause(self):
        """Stop drawing (keeping what was said), e.g. while asking for approval.
        A bubble is closed; the reply continues in a new one afterwards."""
        self._flush()
        self._stop()
        self._close()

    def _show(self, renderable):
        if self._live is None:
            self._live = Live(renderable, console=screen.out, transient=True, refresh_per_second=12)
            self._live.start()
        else:
            self._live.update(renderable)

    def _stop(self):
        if self._live is not None:
            self._live.stop()
            self._live = None

    def _flush(self):
        """Print whatever is left of the current block for good."""
        if self.styled and self._buffer.strip():
            self._print(self._buffer)
        self._buffer = ""

    def _print(self, text):
        """Print finished text for good, in the same layout as the live view."""
        self._stop()
        content = self._markdown(text.strip("\n"))
        if self.title is None:
            screen.out.print(Group(Text(""), content))
            return
        parts = []
        if self._frame is None:
            parts += [Text(""), self._open().top()]
        elif self._has_block:
            parts.append(self._frame.blank())
        parts.append(self._frame.rows(content))
        screen.out.print(Group(*parts))
        self._has_block = True

    def _live_view(self, content):
        """The live block or spinner, laid out exactly as _print will print it
        (plus a temporary bottom edge, so the bubble always looks closed)."""
        if self.title is None:
            return Group(Text(""), content)  # a blank line above every block and the spinner
        frame = self._frame or self._preview_frame()
        parts = []
        if self._frame is None:
            parts += [Text(""), frame.top()]
        elif self._has_block:
            parts.append(frame.blank())
        parts += [frame.rows(content), frame.bottom()]
        return Group(*parts)

    def _bubble_title(self):
        title = f"{self.title} ({_text('bubble_continued', 'continued')})" if self._continued else self.title
        icon = _symbol("bubble_agent_icon", "🤖")
        return f"{icon} {title}" if icon else title

    def _preview_frame(self):
        return BubbleFrame(self._bubble_title())

    def _open(self):
        self._frame = self._preview_frame()
        self._has_block = False
        return self._frame

    def _close(self):
        if self._frame is not None:
            screen.out.print(self._frame.bottom())
            self._frame = None
            self._has_block = False
            self._continued = True

    def _markdown(self, text):
        return _Trimmed(ReplyMarkdown(separate_tables(text), code_theme=current_theme().code_theme))


def reply(title=None):
    """A Reply; with a title (the role's name) it sits in a chat bubble."""
    return Reply(title)


@contextmanager
def paused():
    """Pause the current reply's spinner (if any) for a question; resume after."""
    current = screen.reply
    if current is not None:
        current.pause()
    try:
        yield
    finally:
        if current is not None and screen.reply is current:
            current.thinking()


class ShowProgress:
    """Wraps a tool provider so the spinner says what is running, in the same
    words as the approval box ("Updating STOS-9 in Jira…")."""

    def __init__(self, tools):
        self._tools = tools

    def __getattr__(self, name):
        """Everything else (definitions, is_read_only, is_read_only_call,
        refusal, ...) is the wrapped provider's, including whether it exists:
        the approval gate checks for optional methods with getattr."""
        return getattr(self._tools, name)

    def call(self, name, arguments):
        current = screen.reply
        if current is not None:
            current.working(describe(name, arguments).progress)
        try:
            return self._tools.call(name, arguments)
        finally:
            if current is not None and screen.reply is current:
                current.thinking()


def end_block():
    """End the current block of answer text (printing it) and show the spinner.
    Called before every tool call, run or refused, so text from the next model
    step starts a new paragraph instead of merging into the last line."""
    if screen.reply is not None:
        screen.reply.thinking()


# --- approvals ----------------------------------------------------------------


def approve(description, name, arguments):
    """Ask whether to run a tool call. True only for an explicit yes (for a
    dangerous action: `yes` typed in full). Raises EOFError / KeyboardInterrupt."""
    if is_plain():
        status("approve", description.sentence + (" (cannot be undone)" if description.dangerous else ""))
        screen.console.print(json.dumps(arguments, indent=2, ensure_ascii=False), markup=False, soft_wrap=True)
        question = "Type 'yes' to run this tool: " if description.dangerous else "Run this tool? [y/N] "
        return _accepted(input(question), description.dangerous)

    screen.console.print()
    screen.console.print(_approval_box(description))
    key = "approval_danger_prompt" if description.dangerous else "approval_prompt"
    question = _text(key, "Type yes to confirm: " if description.dangerous else "Allow this? ")
    while True:
        answer = styled_input(Text(question, style="approval.prompt"), history=False).strip().lower()
        if answer in {"d", "details"}:
            _show_details(name, arguments)
            continue
        return _accepted(answer, description.dangerous)


def exit_key():
    """The key that ends input in this terminal (Ctrl+D; Ctrl+Z then Enter on Windows)."""
    return "Ctrl+Z then Enter" if os.name == "nt" else "Ctrl+D"


def show_env_problems(report):
    """The settings check failed: list the missing variables in a red box and
    say to add them to .env (based on .env.example). Stays on screen after
    leaving, so it can be read while editing .env."""
    names = Table.grid(padding=(0, 2))
    for name in report.missing_names:
        names.add_row(Text("•", style="approval.label"), Text(name, style="approval.action"))
    steps = _text(
        "env_steps", "Add them to your .env file (see .env.example), then press {key} and type qa_harness to start again.",
    ).replace("{key}", exit_key())
    screen.console.print()
    screen.console.print(Boxed(
        Group(
            Text(_text("env_intro", "These environment variables are missing:"), style="approval.value"),
            Text(""), names, Text(""),
            Text(steps, style="approval.hint"),
        ),
        _text("env_title", "Settings needed"),
        border="approval.danger.border", label="box.label.danger", tab="box.tab.danger",
    ))


def wait_for_exit_key():
    """Wait until the user presses the exit key (or Ctrl+C)."""
    while True:
        try:
            input()
        except (EOFError, KeyboardInterrupt):
            return
        screen.console.print(Text(f"Press {exit_key()} to leave.", style="note"))


def confirm_exit():
    """Ask before leaving, because the conversation history will be lost.
    True to leave: y/yes, or Ctrl-D again. Ctrl-C or anything else stays."""
    yes = {"y", "yes"}
    if is_plain():
        try:
            return input("Exit and lose this conversation's history? [y/N] ").strip().lower() in yes
        except EOFError:
            return True
        except KeyboardInterrupt:
            blank()
            return False
    screen.console.print()
    screen.console.print(Boxed(
        Group(
            Text(_text("exit_warning", "Your conversation history will be lost."), style="approval.action"),
            Text(""),
            Text(_text("exit_hint", "Type y to confirm, or n to cancel."), style="approval.hint"),
        ),
        _text("exit_title", "Leave QA Harness?"),
        border="approval.danger.border", label="box.label.danger", tab="box.tab.danger",
    ))
    try:
        answer = styled_input(Text(_text("exit_prompt", "Exit? "), style="approval.prompt"), history=False)
    except EOFError:
        return True
    except KeyboardInterrupt:
        blank()
        return False
    return answer.strip().lower() in yes


def _accepted(answer, dangerous):
    answer = answer.strip().lower()
    return answer == "yes" if dangerous else answer in {"y", "yes"}


def _approval_box(description):
    prefix = "approval.danger" if description.dangerous else "approval"
    parts = [Text(description.action, style="approval.action")]
    if description.details:
        table = Table.grid(padding=(0, 3))
        for label, value in description.details:
            table.add_row(Text(label, style="approval.label"), Text(value, style="approval.value"))
        parts += [Text(""), table]
    hint = _text(
        "approval_danger_hint" if description.dangerous else "approval_hint",
        "yes to confirm · anything else cancels · d details" if description.dangerous else "y yes · n no · d details",
    )
    parts += [Text(""), Text(hint, style="approval.hint")]  # inside, so never cut off
    return Boxed(
        Group(*parts),
        description.system or _text("approval_title", "Approval needed"),
        border=f"{prefix}.border",
        label="box.label.danger" if description.dangerous else "box.label",
        tab="box.tab.danger" if description.dangerous else "box.tab",
    )


def _show_details(name, arguments):
    body = json.dumps(arguments, indent=2, ensure_ascii=False)
    screen.console.print(
        Boxed(
            Syntax(body, "json", theme=current_theme().code_theme, background_color="default"),
            name, border="approval.label", padding=(0, 1),
        )
    )


# --- helpers --------------------------------------------------------------------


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
