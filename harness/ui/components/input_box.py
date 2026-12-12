"""The input box (prompt_toolkit): the tip header, a divider, and a typing area that
wraps between words inside the box."""

import re

from rich.text import Text

from harness.ui import render, state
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
    above = [Text(render.edge_top(shape, width), style=border)]
    hint = state._text("prompt_hint")
    if hint:
        tip = Text.assemble(" ", (state._symbol("tip_icon", "💡"), "tip.label"), " ", (hint, "tip.text"))
        tip.truncate(inner - 1)
        tip.pad_right(inner - tip.cell_len)
        above += [
            Text.assemble((shape.mid_left, border), tip, (shape.mid_right, border)),
            Text(render.edge_divider(shape, width), style=border),
        ]
    row = Text.assemble(" " * (width - 1), (shape.mid_right, border))
    below = [Text(render.edge_bottom(shape, width), style=border)]
    return above, row, below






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
    area, mapping cursor positions across the added spaces. `width` is a number
    or a function returning one (the box follows the window's width)."""
    from prompt_toolkit.formatted_text.utils import fragment_list_to_text
    from prompt_toolkit.layout.processors import Processor, Transformation

    current = width if callable(width) else (lambda: width)

    class WordWrap(Processor):
        def apply_transformation(self, ti):
            text = fragment_list_to_text(ti.fragments)
            padding = word_wrap_padding(text, current())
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


def rows_added_by_rewrap(lengths, cursor_x, columns):
    """How many more rows a drawing takes up above the cursor after the window
    narrows to `columns`, in terminals that re-wrap long lines on resize (VS
    Code, Cursor, Windows Terminal, iTerm2, GNOME...). `lengths` are the widths
    of the rows drawn above the cursor's row; `cursor_x` is its column. A row
    wider than the window becomes several rows, and so does the cursor's own
    row if the cursor is past the new edge. 0 when everything still fits."""
    if columns <= 0:
        return 0
    extra = sum(max(0, -(-length // columns) - 1) for length in lengths)
    return extra + cursor_x // columns


def _drawn_width(row):
    """Columns a prompt_toolkit screen row puts on the terminal: up to its last
    visible character (plain trailing spaces aren't written)."""
    ends = [x + cell.width for x, cell in row.items() if cell.char != " " or "bg:" in cell.style]
    return max(ends, default=0)


def _rewrap_rows(renderer, columns):
    """rows_added_by_rewrap for what `renderer` drew last (0 before the first draw)."""
    screen, cursor = renderer._last_screen, renderer._cursor_pos
    if screen is None:
        return 0
    lengths = [_drawn_width(screen.data_buffer[y]) for y in range(cursor.y)]
    return rows_added_by_rewrap(lengths, cursor.x, columns)


def _resize_safe_application():
    """prompt_toolkit's Application, but a window resize doesn't leave copies of
    the box behind. On resize prompt_toolkit moves the cursor up as many rows
    as it drew and erases from there. When the window narrows, though, many
    terminals re-wrap the rows that no longer fit, so the box now takes up
    more rows and the erase starts too low: each resize step left another copy
    of the box. So first move up past the rows the re-wrap added."""
    from prompt_toolkit.application import Application

    class ResizeSafeApplication(Application):
        def _on_resize(self):
            extra = _rewrap_rows(self.renderer, self.output.get_size().columns)
            if extra:
                self.output.cursor_up(extra)
            super()._on_resize()

    return ResizeSafeApplication


def input_app(width=None, input=None, output=None):
    """The input box as a small inline prompt_toolkit app: the top edge, the tip
    header and divider, the typing area between the side borders (it wraps at
    the box's inner edge and the box grows), and the bottom edge. Enter returns
    the text; Ctrl-D on an empty line raises EOFError; Ctrl-C KeyboardInterrupt.
    What it drew is erased when it finishes. Without `width` the box follows
    the window: it's redrawn at input_box_width() of the window's new width
    whenever the window is resized."""
    from prompt_toolkit.application import get_app
    from prompt_toolkit.buffer import Buffer
    from prompt_toolkit.history import InMemoryHistory
    from prompt_toolkit.key_binding import KeyBindings, merge_key_bindings
    from prompt_toolkit.key_binding.defaults import load_key_bindings
    from prompt_toolkit.layout import HSplit, Layout, VSplit, Window
    from prompt_toolkit.layout.controls import BufferControl, FormattedTextControl

    if state.screen.history is None:
        state.screen.history = InMemoryHistory()

    def box_width():
        return width or input_box_width(get_app().output.get_size().columns)

    drawn = {}  # box width -> (rows above the typing row, rows below), as fragments

    def rows(w):
        if w not in drawn:
            drawn.clear()
            above, _row, below = input_box(w)
            drawn[w] = ([render.pt_fragments(t) for t in above], [render.pt_fragments(t) for t in below])
        return drawn[w]

    above, _row, below = input_box(width or INPUT_MIN_WIDTH)  # only how many rows there are matters here
    shape = state.current_theme().box
    border = render.pt_style("input.border")
    buffer = Buffer(history=state.screen.history, multiline=False)
    label = Text(f"{state._symbol('prompt', '>')} ", style="prompt.label")
    first = render.pt_fragments(label)
    indent = [("", " " * label.cell_len)]

    def prefix(line, wrap_count):
        return first if line == 0 and wrap_count == 0 else indent

    def line(part, index):
        return Window(
            FormattedTextControl(lambda: rows(box_width())[part][index]),
            height=1, width=box_width, dont_extend_width=True,
        )

    def text_width():  # columns for your text on each line
        return max(1, box_width() - 4 - label.cell_len)

    typing = Window(
        BufferControl(buffer=buffer, input_processors=[_word_wrap_processor(text_width)]),
        wrap_lines=True, get_line_prefix=prefix, width=lambda: max(1, box_width() - 4), dont_extend_height=True,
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

    tops = [line(0, i) for i in range(len(above))]
    bottoms = [line(1, i) for i in range(len(below))]
    return _resize_safe_application()(
        layout=Layout(HSplit([Window(height=1)] + tops + [row] + bottoms), focused_element=typing),
        key_bindings=merge_key_bindings([load_key_bindings(), bindings]),
        full_screen=False, erase_when_done=True, input=input, output=output,
    )


def read_in_box():
    """Run the input box and return what was typed. The box follows the
    window's width, so a resize redraws it to fit."""
    return input_app().run()


def ask_prompt():
    """Wait for the user's next request in the input box: the tip as a header,
    a dividing line, then the area you type in, which wraps inside the box.
    Raises EOFError / KeyboardInterrupt like input()."""
    if state.is_plain():
        return input("\n> ")
    return read_in_box()
