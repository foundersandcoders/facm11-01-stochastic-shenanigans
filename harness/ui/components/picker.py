"""The role picker (arrow keys, with the theme switcher) and its numbered fallback."""

import os
import sys

from rich.console import Group
from rich.live import Live
from rich.table import Table
from rich.text import Text

from harness import theme as themes
from harness.ui import keys, state, term
from harness.ui.components import box, header


def menu(title, options):
    """Numbered list of (key, label) pairs (plain mode and fallback)."""
    state.screen.console.print(Text(title, style="picker.title"))
    for i, (key, label) in enumerate(options, 1):
        state.screen.console.print(
            Text.assemble(f"  {i}. ", (f"{key:<4}", "picker.key"), (f" {label}", "picker.option"))
        )


def can_pick():
    """Whether the arrow-key picker works here: styled output, a real keyboard,
    and a way to read single keys (msvcrt on Windows, termios elsewhere). Git
    Bash/mintty has no console stdin, so it gets the numbered menu instead."""
    if state.is_plain() or not term._isatty(sys.stdin):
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
    state.screen.theme = theme
    state.screen.console.push_theme(theme.rich())
    if state.screen.painted:
        state.screen.console.style = theme.styles.get("text")
        term._write_terminal(term.terminal_codes(theme))


def pick(options, title=None, hint=None, read=None, header_path=None, theme_names=None):
    """Arrow-key choice from (key, label) pairs in a box. Returns the key, or
    None if cancelled (Esc, Ctrl-C, Ctrl-D). `read` returns one key name and is
    replaceable for tests.

    With header_path, the picker is a full screen with the header bar on top
    (no profile yet). It is redrawn several times a second from the current
    terminal size, so it adapts when the window is resized.

    With theme_names, a "Theme ◀ name ▶" row lets ←/→ switch theme, previewed
    live. Enter keeps and saves it; cancelling goes back to the starting one."""
    title = title or state._text("picker_title", "What is your role?")
    default_hint = "↑/↓ role · ←/→ theme · Enter to choose" if theme_names else "↑/↓ to move · Enter to choose"
    hint = hint or state._text("picker_theme_hint" if theme_names else "picker_hint", default_hint)
    pointer = state._symbol("pointer", "❯")
    index = 0
    start_theme = state.current_theme()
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
                (f"{state._text('picker_theme_label', 'Theme')}  ", "picker.key"), ("◀ ", "picker.key"),
                (theme_names[theme_index], "picker.selected"), (" ▶", "picker.key"),
            )]
        panel = box.Boxed(
            Group(*rows, Text(""), Text(hint, style="picker.hint")),  # inside, so never cut off
            title, border="picker.border",
        )
        if header_path is None:
            return panel
        return Group(header.header_bar(None, str(header_path), state.screen.console.size.width), Text(""), panel)

    full_screen = header_path is not None
    with keys._single_keys() as read_keys:
        read = read or read_keys
        with Live(
            get_renderable=render, console=state.screen.console, transient=True, screen=full_screen,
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
    if theme_names and state.current_theme().name != start_theme.name:
        if choice is None:  # cancelled: back to the theme you started with
            state.use_theme(start_theme)
            if state.screen.painted:
                term._write_terminal(term.terminal_codes(start_theme))
        else:
            themes.save_selected_theme(state.current_theme().name)
            state.use_theme(state.current_theme())  # fresh consoles with the new theme
    return choice
