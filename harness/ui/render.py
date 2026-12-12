"""Shared rendering helpers: things drawn from other renderables (cropped, trimmed, framed)."""

from rich.segment import Segment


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
