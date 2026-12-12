"""The loading screen ("Loading QA Harness...", "Logging off...") and the frame the
terminal hook draws before Python starts."""

import os
import sys
import time
from contextlib import contextmanager

from rich.align import Align
from rich.console import Console, Group
from rich.live import Live
from rich.spinner import Spinner
from rich.text import Text

from harness.ui import state, term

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
    state.screen.frame = True
    try:
        state.screen.loading_since = float(since)
    except ValueError:
        state.screen.loading_since = None


def leave_terminal_frame():
    """Leave the shell's loading frame (if any) so output isn't drawn over it."""
    if state.screen.frame:
        state.screen.frame = False
        term._write_terminal("\x1b[?1049l\x1b[?25h")  # main screen, cursor back on


def loading_lines(theme=None):
    """The first loading frame as styled text for the shell hook to draw before
    Python is up: [(width, ansi_text), ...] for the message line and the detail
    line, matching loading_screen("Connecting to your tools") exactly."""
    theme = theme or state.current_theme()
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
    theme = state.current_theme()
    message = Text(f" {message or state._text('loading', 'Loading QA Harness...')}", style="loading.text")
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
    if not enabled or state.is_plain() or not (term._isatty(sys.stdout) and term._isatty(sys.stderr)):
        leave_terminal_frame()
        yield lambda detail: None
        return
    shown = {"detail": ""}
    started = state.screen.loading_since or time.time()  # from when the terminal opened, if the hook drew it
    state.screen.loading_since = None  # only the first loading screen counts from the terminal opening
    state.screen.frame = False  # Live takes over the alternate screen, and leaves it on exit
    with Live(
        console=state.screen.console, screen=True, transient=True, refresh_per_second=12,
        # console.size is read on every refresh, so resizing the window re-centres it
        get_renderable=lambda: loading_screen(shown["detail"], height=state.screen.console.size.height, message=message),
    ) as live:
        live.refresh()  # draw straight away (Live skips the first draw with get_renderable)
        yield lambda detail: (shown.update(detail=detail), live.refresh())
        time.sleep(max(0.0, min_seconds - (time.time() - started)))


def logging_off(enabled=True):
    """The loading screen for leaving: "Logging off..." while the tools close."""
    return loading(
        enabled=enabled, message=state._text("logging_off", "Logging off..."), min_seconds=LOGGING_OFF_MIN_SECONDS,
    )
