"""Asking the user something on one line: answer() for questions (approvals,
leaving), read_line() underneath it (prompt_toolkit, like the input box), and
the exit-key wait.

Keys while answering:
- Enter: the typed answer.
- Ctrl-D means "I'm done with this question": each question says what that
  answers (leaving: yes; an approval: no).
- Ctrl-C always means no.
After Ctrl-D or Ctrl-C a blank line is printed, so what follows starts on a
fresh line."""

import os

from rich.text import Text

from harness.ui import render, state


def read_line(prompt, input=None, output=None):
    """Read one line with prompt_toolkit: the coloured `prompt` (a Rich Text with
    theme style names) and full line editing. Each call has its own empty
    history, so answers never come back with ↑ in the input box. Ctrl-D on an
    empty line raises EOFError, Ctrl-C KeyboardInterrupt (like input())."""
    from prompt_toolkit import PromptSession
    from prompt_toolkit.formatted_text import FormattedText

    return PromptSession(input=input, output=output).prompt(FormattedText(render.pt_fragments(prompt)))


def answer(question, plain_question=None, on_eof="", on_interrupt="", style="approval.prompt"):
    """Ask `question` on one line and return the answer, trimmed and lower-cased.
    Styled: a coloured prompt with line editing (prompt_toolkit), kept out of
    the ↑ history (that's for your requests). Plain: `plain_question` (or `question`) with
    input(). Ctrl-D returns `on_eof`, Ctrl-C returns `on_interrupt`."""
    try:
        if state.is_plain():
            typed = input(plain_question or question)
        else:
            typed = read_line(Text(question, style=style))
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
