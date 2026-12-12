"""The input box (prompt_toolkit): the tip header, a divider, and a typing area that
wraps between words inside the box."""

import re

from rich.style import Style
from rich.text import Text

from harness.ui import state
from harness.ui.components import bubbles

INPUT_MIN_WIDTH = 60  # the input box: at least this wide, at most BUBBLE_WIDTH of the window


def input_box_width(total):
    """As wide as the tip header needs, at least INPUT_MIN_WIDTH, at most the
    bubbles' share of the window (and never wider than the window)."""
    hint = state._text("prompt_hint")
    header_width = Text(f" {state._symbol('tip_icon', '💡')} {hint} ").cell_len + 2 if hint else 0
    widest = max(INPUT_MIN_WIDTH, int(total * bubbles.BUBBLE_WIDTH))
    return min(total, max(INPUT_MIN_WIDTH, min(header_width, widest)))


def input_box(width):
    """The input box: the tip as a header row, a dividing line, the row you
    type in (only its right border is drawn; the prompt draws the left), and
    the bottom edge. Returns the lines above the input row, the input row, and
    the lines below it."""
    shape = state.current_theme().box
    inner = width - 2
    border = "input.border"
    above = [Text.assemble((shape.top_left + shape.top * inner + shape.top_right, border))]
    hint = state._text("prompt_hint")
    if hint:
        tip = Text.assemble(" ", (state._symbol("tip_icon", "💡"), "tip.label"), " ", (hint, "tip.text"))
        tip.truncate(inner - 1)
        tip.pad_right(inner - tip.cell_len)
        above += [
            Text.assemble((shape.mid_left, border), tip, (shape.mid_right, border)),
            Text.assemble((shape.head_row_left + shape.head_row_horizontal * inner + shape.head_row_right, border)),
        ]
    row = Text.assemble(" " * (width - 1), (shape.mid_right, border))
    below = [Text.assemble((shape.bottom_left + shape.bottom * inner + shape.bottom_right, border))]
    return above, row, below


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

    if state.screen.history is None:
        state.screen.history = InMemoryHistory()
    above, _row, below = input_box(width)
    shape = state.current_theme().box
    border = pt_style("input.border")
    buffer = Buffer(history=state.screen.history, multiline=False)
    label = Text(f"{state._symbol('prompt', '>')} ", style="prompt.label")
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
        Window(char=shape.mid_left, width=1, style=border), Window(char=" ", width=1), typing,
        Window(char=" ", width=1), Window(char=shape.mid_right, width=1, style=border),
    ])
    bindings = KeyBindings()

    @bindings.add("enter")
    def _send(event):
        buffer.append_to_history()
        event.app.exit(result=buffer.text)

    @bindings.add("c-d")
    def _eof(event):
        if buffer.text:
            buffer.delete()
        else:
            event.app.exit(exception=EOFError())

    @bindings.add("c-c")
    def _interrupt(event):
        event.app.exit(exception=KeyboardInterrupt())

    return Application(
        layout=Layout(HSplit([Window(height=1)] + [line(t) for t in above] + [row] + [line(t) for t in below]),
                      focused_element=typing),
        key_bindings=merge_key_bindings([load_key_bindings(), bindings]),
        full_screen=False, erase_when_done=True, input=input, output=output,
    )


def read_in_box():
    """Run the input box and return what was typed."""
    return input_app(input_box_width(state.screen.console.size.width)).run()


def ask_prompt():
    """Wait for the user's next request in the input box: the tip as a header,
    a dividing line, then the area you type in, which wraps inside the box.
    Raises EOFError / KeyboardInterrupt like input()."""
    if state.is_plain():
        return input("\n> ")
    return read_in_box()
