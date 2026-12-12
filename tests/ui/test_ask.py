"""One-line questions and line editing."""

import re

import pytest
from rich.text import Text  # noqa: E402
from ui_helpers import STOS_9, keys  # noqa: F401

from harness import (
    ui,
)
from harness.approval import ask_in_terminal  # noqa: E402


def test_line_editing_is_available():
    assert ui.readline is not None  # Linux/macOS: arrow keys and history work in input()


def test_styled_prompt_marks_colour_codes_as_zero_width(tty, monkeypatch):
    seen = []
    monkeypatch.setattr("builtins.input", lambda prompt="": seen.append(prompt) or "x")
    assert ui.styled_input(Text("You ❯ ", style="prompt.label")) == "x"
    prompt = seen[0]
    assert "You ❯ " in prompt
    codes = re.findall(r"\x1b\[[0-9;]*m", prompt)
    assert codes and all(f"\x01{code}\x02" in prompt for code in codes)  # readline counts them as zero width


def test_plain_prompt_has_no_codes(monkeypatch):
    seen = []
    monkeypatch.setattr("builtins.input", lambda prompt="": seen.append(prompt) or "x")
    ui.styled_input(Text("Exit? ", style="approval.prompt"))
    assert seen == ["Exit? "]


def test_yes_no_answers_stay_out_of_the_history(tty, monkeypatch):
    def typed(answer):
        def fake_input(prompt=""):
            ui.readline.add_history(answer)  # what readline does for a real input() line
            return answer
        return fake_input

    ui.readline.clear_history()
    monkeypatch.setattr("builtins.input", typed("find tickets ready for refinement"))
    ui.styled_input(Text("You ❯ "))
    monkeypatch.setattr("builtins.input", typed("n"))
    ui.styled_input(Text("Allow this? "), history=False)
    length = ui.readline.get_current_history_length()
    assert ui.readline.get_history_item(length) == "find tickets ready for refinement"
    ui.readline.clear_history()


def test_answer_is_trimmed_and_lower_cased(monkeypatch):
    monkeypatch.setattr("builtins.input", lambda prompt="": "  YES ")
    assert ui.ask.answer("Allow this? ") == "yes"


@pytest.mark.parametrize("error, expected", [(EOFError, "on-eof"), (KeyboardInterrupt, "on-interrupt")])
def test_ctrl_d_and_ctrl_c_give_each_question_its_own_answer(monkeypatch, capsys, error, expected):
    def press(prompt=""):
        raise error

    monkeypatch.setattr("builtins.input", press)
    assert ui.ask.answer("Q? ", on_eof="on-eof", on_interrupt="on-interrupt") == expected
    assert capsys.readouterr().err == "\n"  # a blank line, so what follows starts fresh


def test_plain_mode_uses_the_plain_question(monkeypatch):
    seen = []
    monkeypatch.setattr("builtins.input", lambda prompt="": seen.append(prompt) or "n")
    ui.ask.answer("Exit? ", plain_question="Exit and lose this conversation's history? [y/N] ")
    assert seen == ["Exit and lose this conversation's history? [y/N] "]


def test_ctrl_d_declines_an_approval(monkeypatch):
    def eof(prompt=""):
        raise EOFError

    monkeypatch.setattr("builtins.input", eof)
    assert ask_in_terminal(*STOS_9) is False
