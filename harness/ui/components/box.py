"""Boxes with a title tab on top (Session, picker, approvals, details)."""

from rich.panel import Panel
from rich.text import Text

from harness.ui import render, state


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
            content, box=state.current_theme().box, border_style=border, expand=False, padding=padding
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
        shape = self.panel.box
        rest = max(0, width - inner - 3)
        yield Text(f"╭{'─' * inner}╮", style=self.tab_style)
        yield Text.assemble(("│", self.tab_style), (label, self.label_style), ("│", self.tab_style))
        # The box's top edge, shared with the title box: ├─────┴──────┐
        yield Text.assemble(
            ("├", self.tab_style), ("─" * inner, self.tab_style), ("┴", self.tab_style),
            (shape.top * rest + shape.top_right, self.border),
        )
        yield from render.emit(render.lines_of(console, self.panel, options, width=width)[1:])  # below its own top edge
