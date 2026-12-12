"""One-line questions and line editing."""


import pytest
from rich.text import Text  # noqa: E402
from ui_helpers import PAL, STOS_9  # noqa: F401

from harness import (
    ui,
)
from harness.approval import ask_in_terminal  # noqa: E402


def test_answer_is_trimmed_and_lower_cased(monkeypatch):
    monkeypatch.setattr("builtins.input", lambda prompt="": "  YES ")
    assert ui.ask.answer("Allow this? ") == "yes"


@pytest.mark.parametrize(("error", "expected"), [(EOFError, "on-eof"), (KeyboardInterrupt, "on-interrupt")])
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



# --- read_line (prompt_toolkit) -------------------------------------------------------------------

from prompt_toolkit.input import create_pipe_input  # noqa: E402
from prompt_toolkit.output import DummyOutput  # noqa: E402


def read(keys, prompt="Allow this? "):
    with create_pipe_input() as pipe:
        pipe.send_text(keys)
        return ui.ask.read_line(Text(prompt, style="approval.prompt"), input=pipe, output=DummyOutput())


def test_read_line_returns_the_typed_line():
    assert read("yes\r") == "yes"


def test_read_line_has_line_editing():
    assert read("ys\x1b[De\r") == "yes"  # ← then insert


def test_read_line_ctrl_d_and_ctrl_c():
    with pytest.raises(EOFError):
        read("\x04")
    with pytest.raises(KeyboardInterrupt):
        read("y\x03")


def test_answers_never_come_back_with_up_arrow():
    read("n\r")
    assert read("\x1b[A\r") == ""  # each question starts with an empty history


def test_styled_questions_use_read_line_with_the_theme(tty, monkeypatch):
    seen = []
    monkeypatch.setattr(ui.ask, "read_line", lambda prompt, **kw: seen.append(prompt) or " Y ")
    assert ui.ask.answer("Allow this? ") == "y"
    assert seen[0].plain == "Allow this? "
    assert ui.pt_fragments(seen[0])[0][0] == f"fg:{PAL['accent']} bold"
