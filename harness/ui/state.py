"""Shared UI state: the active theme, output modes (plain/verbose), what is on screen, and
the two consoles, in one `screen` object. Plus theme lookups (wording, symbols)."""

from rich.console import Console

from harness import theme as themes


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
