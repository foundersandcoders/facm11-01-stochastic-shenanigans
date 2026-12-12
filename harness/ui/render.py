"""Shared rendering helpers: rendering into lines, border edges for a box shape,
renderables built from other renderables (cropped, trimmed), live screens, and
the theme-to-prompt_toolkit adapters (pt_style, pt_fragments) used by the
input box and one-line questions."""

from contextlib import contextmanager

from rich.live import Live
from rich.segment import Segment
from rich.style import Style
from rich.text import Text

from harness.ui import state


def lines_of(console, renderable, options, width=None, pad=False):
    """Render `renderable` into lines at its natural height (and at `width`, if
    given). The building block for anything that redraws other content."""
    options = options.update(height=None) if width is None else options.update(width=width, height=None)
    return console.render_lines(renderable, options, pad=pad)


def emit(lines):
    """Yield rendered lines as segments, one line each (for __rich_console__)."""
    for line in lines:
        yield from line
        yield Segment.line()


def edge_top(shape, width, label=""):
    """A box's top edge, `width` columns, with `label` after the corner: ┌─ label ───┐."""
    if not label:
        return shape.top_left + shape.top * (width - 2) + shape.top_right
    rest = max(0, width - 3 - Text(label).cell_len)
    return shape.top_left + shape.top + label + shape.top * rest + shape.top_right


def edge_divider(shape, width):
    """The line between a box's header and body: ├────┤."""
    return shape.head_row_left + shape.head_row_horizontal * (width - 2) + shape.head_row_right


def edge_bottom(shape, width):
    """A box's bottom edge: ╰────╯ (or └────┘, depending on the shape)."""
    return shape.bottom_left + shape.bottom * (width - 2) + shape.bottom_right


def pt_style(names):
    """Theme style name(s) -> a prompt_toolkit style string, so the input box
    (drawn by prompt_toolkit) uses the same theme as everything else."""
    style = Style()
    for name in (names if isinstance(names, (list, tuple)) else [names]):
        if name:
            style += Style.parse(state.current_theme().styles.get(name, name))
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


@contextmanager
def live_screen(get_renderable, console, screen=False, auto_refresh=True, refresh_per_second=12):
    """A Live display that redraws `get_renderable()` (so it follows window
    resizes), drawn straight away: Live skips its first draw when it's given
    get_renderable instead of a renderable. screen=True uses the alternate
    screen, which is restored on exit."""
    with Live(
        get_renderable=get_renderable, console=console, transient=True, screen=screen,
        auto_refresh=auto_refresh, refresh_per_second=refresh_per_second,
    ) as live:
        live.refresh()
        yield live


class _LastLines:
    """Render something and keep only its last `count` lines. The live preview
    of a streaming answer must stay shorter than the window: if it's taller,
    the terminal scrolls and the preview can't erase itself, so text shows up
    twice. Rendered lines are what count (a table row can wrap onto several)."""

    def __init__(self, renderable, count):
        self.renderable = renderable
        self.count = max(1, count)

    def __rich_console__(self, console, options):
        yield from emit(lines_of(console, self.renderable, options)[-self.count:])


class _Trimmed:
    """Render something without blank lines at its start or end. Rich adds one
    before a list or table that starts a piece of Markdown; trimming keeps the
    spacing between blocks at exactly one line, live and printed alike."""

    def __init__(self, renderable):
        self.renderable = renderable

    def __rich_console__(self, console, options):
        lines = lines_of(console, self.renderable, options)
        blank = [not "".join(segment.text for segment in line).strip() for line in lines]
        start = next((i for i, b in enumerate(blank) if not b), len(lines))
        end = len(lines) - next((i for i, b in enumerate(reversed(blank)) if not b), len(lines))
        yield from emit(lines[start:end])
