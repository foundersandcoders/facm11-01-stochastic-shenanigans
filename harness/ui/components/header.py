"""The header bar at the top of the screen: QA Harness: <role> ... Path: <folder>."""

from rich.control import ControlType
from rich.measure import Measurement
from rich.segment import Segment
from rich.style import Style
from rich.text import Text

from harness.ui import state, term


def set_header(profile, path):
    """The header bar printed by the next show_info(): QA Harness: <profile> | Path: <path>."""
    state.screen.header = (profile, str(path))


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
    title = state._text("header_title", "QA Harness")
    left = f" {title}: {profile} " if profile else f" {title} "
    label = f"{state._text('header_path', 'Path')}: "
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


def show_header(path, profile=None):
    """Clear the screen and put the header bar at the top, e.g. above the
    persona picker before a profile is chosen. Styled mode only."""
    if state.is_plain():
        return
    term.clear_screen()
    state.screen.console.print(header_bar(profile, str(path), state.screen.console.size.width))
    state.screen.console.print()
