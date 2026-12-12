"""Approvals and the leave-with-a-conversation question."""


import pytest
from ui_helpers import STOS_9, Chatty, answers, run_converse  # noqa: F401

from harness import (
    ui,
)
from harness.approval import ask_in_terminal  # noqa: E402
from harness.describe import describe  # noqa: E402


def test_styled_approval_reads_naturally(tty, monkeypatch, capsys):
    answers(monkeypatch, "y")
    assert ask_in_terminal(*STOS_9) is True
    err = capsys.readouterr().err
    assert "Update STOS-9" in err
    assert "Issue type" in err
    assert "Bug" in err
    assert "Jira" in err
    assert "issue_key" not in err
    assert "{" not in err


def test_details_show_the_raw_call_then_ask_again(tty, monkeypatch, capsys):
    answers(monkeypatch, "d", "n")
    assert ask_in_terminal(*STOS_9) is False
    assert "issue_key" in capsys.readouterr().err


@pytest.mark.parametrize(("typed", "expected"), [("y", False), ("Y", False), ("yes", True), (" YES ", True), ("", False)])
def test_dangerous_actions_need_yes_in_full(tty, monkeypatch, typed, expected):
    answers(monkeypatch, typed)
    assert ask_in_terminal("jira__jira_delete_issue", {"issue_key": "A-1"}) is expected


def test_dangerous_actions_need_yes_in_plain_mode_too(monkeypatch, capsys):
    answers(monkeypatch, "y")
    assert ask_in_terminal("jira__jira_delete_issue", {"issue_key": "A-1"}) is False
    assert "Delete A-1 in Jira (cannot be undone)" in capsys.readouterr().err


def test_plain_approval_keeps_the_json(monkeypatch, capsys):
    answers(monkeypatch, "y")
    assert ask_in_terminal(*STOS_9) is True
    err = capsys.readouterr().err
    assert "[approve] Update STOS-9 in Jira" in err
    assert '"issue_key": "STOS-9"' in err


def test_dangerous_box_uses_the_danger_style(tty):
    box = ui._approval_box(describe("jira__jira_delete_issue", {"issue_key": "A-1"}))
    assert box.panel.border_style == "approval.danger.border"
    assert box.label_style == "box.label.danger"
    assert box.tab_style == "box.tab.danger"


def test_exit_without_a_conversation_leaves_straight_away(monkeypatch):
    monkeypatch.setattr(ui, "confirm_exit", lambda: pytest.fail("nothing to lose: don't ask"))
    run_converse(monkeypatch, Chatty([]), "/exit")


@pytest.mark.parametrize(("answer", "stays"), [("y", False), ("yes", False), ("n", True), ("", True)])
def test_exit_with_a_conversation_asks_first(monkeypatch, answer, stays):
    asked = []
    queue = [answer, "y"]  # if it stays, the second /exit is confirmed
    monkeypatch.setattr("builtins.input", lambda prompt="": asked.append(prompt) or queue.pop(0))
    leftover = run_converse(monkeypatch, Chatty(["hi"]), "/exit", *(["/exit"] if stays else []))
    assert leftover == []  # left only after a yes
    assert asked[0] == "Exit and lose this conversation's history? [y/N] "
    assert len(asked) == (2 if stays else 1)


def test_ctrl_d_at_the_prompt_asks_too(monkeypatch):
    asked = []
    monkeypatch.setattr(ui, "confirm_exit", lambda: asked.append(1) or True)
    run_converse(monkeypatch, Chatty(["hi"]), EOFError())
    assert asked == [1]


def test_styled_exit_confirmation_warns_about_history(tty, monkeypatch, capsys):
    answers(monkeypatch, "n")
    assert ui.confirm_exit() is False
    err = capsys.readouterr().err
    assert "Leave QA Harness?" in err
    assert "Your conversation history will be lost." in err
    assert "Type y to confirm, or n to cancel." in err


def test_exit_confirmation_ctrl_d_leaves_ctrl_c_stays(monkeypatch):
    def eof(_p=""):
        raise EOFError

    def interrupt(_p=""):
        raise KeyboardInterrupt

    monkeypatch.setattr("builtins.input", eof)
    assert ui.confirm_exit() is True
    monkeypatch.setattr("builtins.input", interrupt)
    assert ui.confirm_exit() is False
