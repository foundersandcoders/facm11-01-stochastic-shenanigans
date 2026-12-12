"""Chat bubbles: your message on the left, the frame the agent's reply streams into."""

from rich.panel import Panel
from rich.segment import Segment
from rich.text import Text

from harness.ui import render, state


def show_user_message(text):
    """Replace the input box with the message in a chat bubble on the left,
    titled "You". Styled mode only."""
    if state.is_plain():
        return
    width = state.screen.console.size.width  # the input box has already erased itself
    state.screen.console.print()
    state.screen.console.print(Panel(
        Text(text, style="bubble.user.text"),
        box=state.current_theme().box,
        title=Text(" ".join(p for p in (state._symbol("bubble_user_icon", "💬"), state._text("bubble_user", "You")) if p),
                   style="bubble.user.title"), title_align="left",
        border_style="bubble.user.border", padding=(0, 1), expand=False,
        width=min(Text(text).cell_len + 4, max(30, int(width * BUBBLE_WIDTH))),
    ))


BUBBLE_WIDTH = 0.8  # chat bubbles: share of the window width


class BubbleFrame:
    """Geometry and borders of one chat bubble, fixed when it opens."""

    def __init__(self, title, align="right", border="bubble.agent.border", title_style="bubble.agent.title"):
        total = state.screen.out.size.width
        self.width = max(30, min(total, int(total * BUBBLE_WIDTH)))
        self.indent = total - self.width if align == "right" else 0
        self.title = title
        self.border = border
        self.title_style = title_style
        self.box = state.current_theme().box

    def top(self):
        label = f" {self.title} "
        edge = render.edge_top(self.box, self.width, label)
        corner = len(self.box.top_left + self.box.top)
        return Text.assemble(
            " " * self.indent, (edge[:corner], self.border), (label, self.title_style),
            (edge[corner + len(label):], self.border),
        )

    def bottom(self):
        return Text.assemble(" " * self.indent, (render.edge_bottom(self.box, self.width), self.border))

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
        for line in render.lines_of(console, self.renderable, options, width=inner, pad=True):
            if frame.indent:
                yield Segment(" " * frame.indent)
            yield Segment(frame.box.mid_left + " ", border)
            yield from line
            yield Segment(" " + frame.box.mid_right, border)
            yield Segment.line()
