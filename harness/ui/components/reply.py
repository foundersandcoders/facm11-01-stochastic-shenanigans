"""The agent's reply: streamed Markdown, finished blocks printed once (no jumping),
tables, the spinner, and tool progress."""

from contextlib import contextmanager

from rich.console import Group
from rich.live import Live
from rich.markdown import Markdown, TableElement
from rich.spinner import Spinner
from rich.table import Table
from rich.text import Text

from harness.describe import describe
from harness.ui import render, state
from harness.ui.components import bubbles


class _ReplyTable(TableElement):
    """Tables in the agent's replies: the theme's box shape with column
    dividers and a line under the header, so columns are easy to tell apart.
    Colours: markdown.table.border, markdown.table.header."""

    def __rich_console__(self, console, options):
        table = Table(
            box=state.current_theme().box, border_style="markdown.table.border",
            header_style="markdown.table.header", show_edge=True, padding=(0, 1),
        )
        if self.header is not None and self.header.row is not None:
            for column in self.header.row.cells:
                table.add_column(column.content.copy())
        if self.body is not None:
            for row in self.body.rows:
                table.add_row(*[cell.content for cell in row.cells])
        yield table


class ReplyMarkdown(Markdown):
    """Markdown for the agent's replies, with themed tables."""

    elements = {**Markdown.elements, "table_open": _ReplyTable}


def separate_tables(text):
    """Put a blank line between a table and a line written straight under it.
    In Markdown that line would otherwise become another table row, so the
    paragraph after a table ends up inside it. Code blocks are left alone."""
    out, in_code, previous_is_table = [], False, False
    for line in text.split("\n"):
        stripped = line.strip()
        if stripped.startswith(("```", "~~~")):
            in_code = not in_code
        is_table = not in_code and stripped.startswith("|")
        if previous_is_table and not is_table and stripped and not in_code:
            out.append("")
        out.append(line)
        previous_is_table = is_table
    return "\n".join(out)


def split_finished_blocks(text):
    """Split streamed Markdown into (finished, in_progress). A block (paragraph,
    list, table, ...) is finished once a blank line follows it, except inside
    a code block, which can contain blank lines of its own."""
    cut, in_code, position = 0, False, 0
    lines = text.split("\n")
    for index, line in enumerate(lines[:-1]):  # the last line may still be growing
        position += len(line) + 1
        if line.strip().startswith(("```", "~~~")):
            in_code = not in_code
        elif not in_code and not line.strip() and index > 0 and lines[index - 1].strip():
            cut = position  # just after a blank line that ends a block
    return text[:cut], text[cut:]


class Reply:
    """Shows one agent turn without anything jumping:

    - finished blocks (paragraphs, lists, tables) are printed for good as soon
      as they're complete, and never redrawn;
    - only the block being written is live, below what's already printed;
    - the live view has the same layout as the final print, so finishing a
      block doesn't move it.

    With a title, the turn sits in a chat bubble on the right: its top edge is
    printed with the first content, blocks print inside its side borders, the
    live view adds a temporary bottom edge, and the real bottom edge prints at
    the end. An approval mid-reply closes the bubble; the reply continues in a
    "(continued)" bubble.

    A spinner shows until text arrives and while tools run. When stdout isn't a
    terminal (or with --plain) it streams plain text exactly as before and the
    spinner calls do nothing."""

    def __init__(self, title=None):
        self.styled = not state.is_plain() and state.screen.out.is_terminal
        self.title = title
        self._buffer = ""  # text not printed for good yet (the block being written)
        self._live = None
        self._wrote = False
        self._frame = None  # the open bubble, if any
        self._has_block = False  # something printed in the open bubble already
        self._continued = False

    def __enter__(self):
        state.screen.reply = self
        self.thinking()
        return self

    def __exit__(self, *exc):
        self._flush()
        self._stop()
        self._close()
        state.screen.reply = None
        if not self.styled and self._wrote:
            print()
        return False

    def write(self, text):
        self._wrote = True
        if not self.styled:
            print(text, end="", flush=True)
            return
        self._buffer += text
        finished, self._buffer = split_finished_blocks(self._buffer)
        if finished.strip():
            self._print(finished)
        if self._buffer.strip():
            self._show(self._live_view(render._LastLines(self._markdown(self._buffer), state.screen.out.size.height - 5)))

    def thinking(self):
        self.working(state._text("thinking", "Thinking…"))

    def working(self, label):
        if not self.styled:
            return
        self._flush()
        theme = state.current_theme()
        self._show(self._live_view(Spinner(theme.spinner, text=Text(f" {label}", style="spinner.text"), style="spinner")))

    def pause(self):
        """Stop drawing (keeping what was said), e.g. while asking for approval.
        A bubble is closed; the reply continues in a new one afterwards."""
        self._flush()
        self._stop()
        self._close()

    def _show(self, renderable):
        if self._live is None:
            self._live = Live(renderable, console=state.screen.out, transient=True, refresh_per_second=12)
            self._live.start()
        else:
            self._live.update(renderable)

    def _stop(self):
        if self._live is not None:
            self._live.stop()
            self._live = None

    def _flush(self):
        """Print whatever is left of the current block for good."""
        if self.styled and self._buffer.strip():
            self._print(self._buffer)
        self._buffer = ""

    def _print(self, text):
        """Print finished text for good, in the same layout as the live view."""
        self._stop()
        content = self._markdown(text.strip("\n"))
        if self.title is None:
            state.screen.out.print(Group(Text(""), content))
            return
        parts = []
        if self._frame is None:
            parts += [Text(""), self._open().top()]
        elif self._has_block:
            parts.append(self._frame.blank())
        parts.append(self._frame.rows(content))
        state.screen.out.print(Group(*parts))
        self._has_block = True

    def _live_view(self, content):
        """The live block or spinner, laid out exactly as _print will print it
        (plus a temporary bottom edge, so the bubble always looks closed)."""
        if self.title is None:
            return Group(Text(""), content)  # a blank line above every block and the spinner
        frame = self._frame or self._preview_frame()
        parts = []
        if self._frame is None:
            parts += [Text(""), frame.top()]
        elif self._has_block:
            parts.append(frame.blank())
        parts += [frame.rows(content), frame.bottom()]
        return Group(*parts)

    def _bubble_title(self):
        title = f"{self.title} ({state._text('bubble_continued', 'continued')})" if self._continued else self.title
        icon = state._symbol("bubble_agent_icon", "🤖")
        return f"{icon} {title}" if icon else title

    def _preview_frame(self):
        return bubbles.BubbleFrame(self._bubble_title())

    def _open(self):
        self._frame = self._preview_frame()
        self._has_block = False
        return self._frame

    def _close(self):
        if self._frame is not None:
            state.screen.out.print(self._frame.bottom())
            self._frame = None
            self._has_block = False
            self._continued = True

    def _markdown(self, text):
        return render._Trimmed(ReplyMarkdown(separate_tables(text), code_theme=state.current_theme().code_theme))


def reply(title=None):
    """A Reply; with a title (the role's name) it sits in a chat bubble."""
    return Reply(title)


@contextmanager
def paused():
    """Pause the current reply's spinner (if any) for a question; resume after."""
    current = state.screen.reply
    if current is not None:
        current.pause()
    try:
        yield
    finally:
        if current is not None and state.screen.reply is current:
            current.thinking()


class ShowProgress:
    """Wraps a tool provider so the spinner says what is running, in the same
    words as the approval box ("Updating STOS-9 in Jira…")."""

    def __init__(self, tools):
        self._tools = tools

    def __getattr__(self, name):
        """Everything else (definitions, is_read_only, is_read_only_call,
        refusal, ...) is the wrapped provider's, including whether it exists:
        the approval gate checks for optional methods with getattr."""
        return getattr(self._tools, name)

    def call(self, name, arguments):
        current = state.screen.reply
        if current is not None:
            current.working(describe(name, arguments).progress)
        try:
            return self._tools.call(name, arguments)
        finally:
            if current is not None and state.screen.reply is current:
                current.thinking()


def end_block():
    """End the current block of answer text (printing it) and show the spinner.
    Called before every tool call, run or refused, so text from the next model
    step starts a new paragraph instead of merging into the last line."""
    if state.screen.reply is not None:
        state.screen.reply.thinking()
