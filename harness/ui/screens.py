"""Assembled views: the session screen (header bar + Session box) and redrawing it."""

from rich.table import Table
from rich.text import Text

from harness.ui import state, term
from harness.ui.components import box, header


def show_info():
    """Clear the terminal (screen and scrollback) and draw the header bar and
    the waiting info rows as one box. Used at start and after a /use switch,
    so the old banner and info box never stay on screen."""
    rows, state.screen.info[:] = state.screen.kept + state.screen.info, []
    pending, state.screen.header = state.screen.header, None
    if state.is_plain():
        return
    state.screen.last_view = (pending, rows)
    if pending:
        term.clear_screen()
        state.screen.console.print(header.header_bar(*pending, state.screen.console.size.width))
        state.screen.console.print()
    if not rows:
        return
    table = Table.grid(padding=(0, 3))
    for label, value in rows:
        table.add_row(Text(label, style="welcome.label"), Text(str(value), style="welcome.value"))
    state.screen.console.print(box.Boxed(table, state._text("welcome_title", "Session"), border="banner.border"))


def redraw_last_view():
    """Draw the last header and info box again (e.g. after the /use picker was cancelled)."""
    if state.screen.last_view is None:
        return
    view_header, rows = state.screen.last_view
    state.screen.header = view_header
    state.screen.info[:] = rows[len(state.screen.kept):]  # show_info adds the kept rows itself
    show_info()
