"""Status lines (`[tag] message`) and the Session box's info rows."""

from rich.text import Text

from harness.ui import state
from harness.ui.components import loading


def status(tag, message="", style=None):
    """Print `[tag] message`, with the tag coloured. Text is never parsed as
    Rich markup, so brackets in messages are safe."""
    loading.leave_terminal_frame()  # e.g. an error before the loading screen took over
    styles = state.current_theme().styles
    name = f"status.{tag.split(':')[0]}"
    line = Text.assemble((f"[{tag}]", style or (name if name in styles else "status.tag")))
    if message:
        line.append(f" {message}", style="status.message")
    state.screen.console.print(line, soft_wrap=True)  # never break long paths across lines


def info(tag, message, label, value, technical=False, keep=False):
    """Session information. Plain: printed now as `[tag] message` (skipped if
    message is None). Styled: a row in the next Session box (technical rows
    only with --verbose). keep=True rows describe the whole session rather
    than the persona, so every later Session box shows them too."""
    if state.is_plain():
        if message is not None:
            status(tag, message)
        return
    if technical and not state.screen.verbose:
        return
    (state.screen.kept if keep else state.screen.info).append((label, value))


def blank():
    state.screen.console.print()


def note(key, default):
    """A short themed line of wording (styled mode only), e.g. after a decline."""
    if not state.is_plain():
        state.screen.console.print(Text(state._text(key, default), style="note"))
