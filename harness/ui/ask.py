"""Asking the user something on one line: answer() for questions (approvals,
leaving), styled_input() underneath it, and the exit-key wait.

Keys while answering:
- Enter: the typed answer.
- Ctrl-D means "I'm done with this question": each question says what that
  answers (leaving: yes; an approval: no).
- Ctrl-C always means no.
After Ctrl-D or Ctrl-C a blank line is printed, so what follows starts on a
fresh line."""

import os
import re

from rich.text import Text

from harness.ui import state

try:  # line editing for input(): arrow keys, Home/End, and ↑/↓ for earlier prompts
    import readline
except ImportError:  # e.g. Python on Windows without pyreadline3
    readline = None


def styled_input(prompt, history=True):
    """input() with a coloured prompt that line editing understands. The prompt
    is passed to input() itself (not printed first), with its colour codes
    marked as zero-width (\\001 ... \\002), so readline knows where typing
    starts: arrow keys, Home/End and history recall don't garble the line."""
    with state.screen.console.capture() as captured:
        state.screen.console.print(prompt, end="")
    text = captured.get()
    if readline is not None:
        text = re.sub(r"(\x1b\[[0-9;]*m)", "\x01\\1\x02", text)
    answer = input(text)
    if not history and readline is not None and answer.strip():
        # y/n answers shouldn't come back with ↑: that's for earlier requests
        length = readline.get_current_history_length()
        if length and readline.get_history_item(length) == answer:
            readline.remove_history_item(length - 1)
    return answer


def answer(question, plain_question=None, on_eof="", on_interrupt="", style="approval.prompt"):
    """Ask `question` on one line and return the answer, trimmed and lower-cased.
    Styled: a coloured prompt with line editing, kept out of the ↑ history
    (that's for your requests). Plain: `plain_question` (or `question`) with
    input(). Ctrl-D returns `on_eof`, Ctrl-C returns `on_interrupt`."""
    try:
        if state.is_plain():
            typed = input(plain_question or question)
        else:
            typed = styled_input(Text(question, style=style), history=False)
    except EOFError:
        state.screen.console.print()
        return on_eof
    except KeyboardInterrupt:
        state.screen.console.print()
        return on_interrupt
    return typed.strip().lower()


def exit_key():
    """The key that ends input in this terminal (Ctrl+D; Ctrl+Z then Enter on Windows)."""
    return "Ctrl+Z then Enter" if os.name == "nt" else "Ctrl+D"


def wait_for_exit_key():
    """Wait until the user presses the exit key (or Ctrl+C)."""
    while True:
        try:
            input()
        except (EOFError, KeyboardInterrupt):
            return
        state.screen.console.print(Text(f"Press {exit_key()} to leave.", style="note"))
