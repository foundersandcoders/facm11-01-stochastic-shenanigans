"""The agent's reply: streaming, tables, spacing, progress."""

import re

import pytest
from ui_helpers import STOS_9, TABLE_THEN_TEXT, answers, rgb, screen_lines  # noqa: F401

from harness import theme as themes
from harness import (
    ui,
)
from harness.approval import ask_in_terminal  # noqa: E402


def test_plain_reply_streams_text_unchanged(capsys):
    with ui.reply() as reply:
        reply.write("**hi**")
        reply.write(" there")
    assert capsys.readouterr().out == "**hi** there\n"


def test_plain_reply_with_no_text_prints_nothing(capsys):
    with ui.reply():
        pass
    assert capsys.readouterr().out == ""


def test_styled_reply_renders_markdown_once(styled_out, capsys):
    with ui.reply() as reply:
        reply.write("# Title\n\nSome **bold** text")
    out = capsys.readouterr().out
    assert "**" not in out and "#" not in out.replace("\x1b[", "")  # rendered, not raw markdown
    assert out.count("Some") >= 1 and "bold" in out


def test_tool_progress_flushes_text_and_shows_what_runs(styled_out, monkeypatch):
    seen = []

    class Tools:
        def definitions(self):
            return []

        def call(self, name, arguments):
            seen.append(ui.screen.reply._live is not None)
            return "ok", False

    progress = ui.ShowProgress(Tools())
    shown = []
    with ui.reply() as reply:
        monkeypatch.setattr(reply, "working", lambda label: shown.append(label))
        reply.write("Let me check.")
        assert progress.call(*STOS_9) == ("ok", False)
    assert shown[0] == "Updating STOS-9 in Jira…"


def test_show_progress_passes_through_read_only():
    class Tools:
        def is_read_only(self, name):
            return name == "read_file"

    progress = ui.ShowProgress(Tools())
    assert progress.is_read_only("read_file") and not progress.is_read_only("write_file")


def test_approval_pauses_the_spinner(styled_out, monkeypatch):
    answers(monkeypatch, "y")
    with ui.reply() as reply:
        assert reply._live is not None  # thinking spinner
        live_during = []
        monkeypatch.setattr(ui, "approve", lambda *a: live_during.append(reply._live) or True)
        ask_in_terminal(*STOS_9)
        assert live_during == [None]  # stopped while asking
        assert reply._live is not None  # spinner back afterwards


def test_a_decline_is_confirmed_to_the_user(tty, monkeypatch, capsys):
    answers(monkeypatch, "n")
    assert ask_in_terminal(*STOS_9) is False
    assert "Cancelled. Nothing was changed." in capsys.readouterr().err


def test_plain_decline_adds_no_extra_line(monkeypatch, capsys):
    answers(monkeypatch, "n")
    ask_in_terminal(*STOS_9)
    assert "Cancelled" not in capsys.readouterr().err


def test_text_after_a_refused_tool_starts_a_new_block(styled_out, capsys):
    from harness.approval import GatedTools

    class Tools:
        def definitions(self):
            return [{"name": STOS_9[0]}]

        def call(self, name, arguments):
            raise AssertionError("never runs")

    gate = GatedTools(Tools(), ask=None, before_call=ui.end_block)  # -p: writes are refused
    with ui.reply() as reply:
        reply.write("- update its type\n")
        gate.call(*STOS_9)
        reply.write("Done.")
    out = capsys.readouterr().out
    assert "update its type Done" not in out and "Done." in out


def test_show_progress_keeps_optional_provider_methods_optional():
    class Shell:
        def is_read_only_call(self, name, arguments):
            return arguments["command"] == "git status"

        def refusal(self, name, arguments):
            return None

    class Plain:
        pass

    progress = ui.ShowProgress(Shell())
    assert progress.is_read_only_call("bash", {"command": "git status"}) is True
    assert progress.refusal("bash", {}) is None
    assert getattr(ui.ShowProgress(Plain()), "is_read_only_call", None) is None


def test_separate_tables_adds_a_blank_line_after_a_table():
    out = ui.separate_tables(TABLE_THEN_TEXT)
    assert "| Software Engineering | dev |\n\nParagraph straight after the table." in out


def test_separate_tables_leaves_code_and_spaced_tables_alone():
    code = "```\n| not | a table |\ntext\n```"
    assert ui.separate_tables(code) == code
    spaced = "| a | b |\n|---|---|\n| 1 | 2 |\n\nText."
    assert ui.separate_tables(spaced) == spaced


def test_reply_tables_have_column_dividers_and_the_paragraph_stays_outside():
    ui.use_theme(themes.default())
    rows = [r.rstrip() for r in screen_lines(ui.ReplyMarkdown(ui.separate_tables(TABLE_THEN_TEXT)), 70, 20)]
    table = [r for r in rows if r.startswith(("┌", "│", "├", "╰"))]
    assert table[0].startswith("┌") and "┬" in table[0]  # top edge with column joins
    assert any("│ Role" in r and "│ Shorthand" in r for r in table)  # dividers between columns
    assert any(r.startswith("├") and "┼" in r for r in table)  # line under the header
    assert table[-1].startswith("╰") and "┴" in table[-1]  # rounded bottom, like the other boxes
    after = rows[rows.index(table[-1]) + 1:]
    assert any(r.strip() == "Paragraph straight after the table." for r in after)  # not inside the table


def test_reply_table_colours_come_from_the_theme(tty, capsys):
    ui.screen.console.print(ui.ReplyMarkdown("| A | B |\n|---|---|\n| 1 | 2 |"))
    err = capsys.readouterr().err
    assert f"38;2;{rgb('border')}m┌" in err  # border: markdown.table.border
    assert f"1;38;2;{rgb('strong')}mA" in err  # header: bold strong


def test_each_part_of_a_reply_gets_a_blank_line_before_it(styled_out, monkeypatch, capsys):
    monkeypatch.setattr(ui.Reply, "_show", lambda self, renderable: None)  # no live preview: just what's printed
    monkeypatch.setattr(ui.Reply, "_stop", lambda self: None)
    with ui.reply() as reply:
        reply.write("I'll search Jira.")
        reply.thinking()  # a tool call ends the first part
        reply.write("No status is called that.\n")
        reply.thinking()
        reply.write("Here is the answer.")
    lines = [re.sub(r"\x1b\[[0-9;]*m", "", l).rstrip() for l in capsys.readouterr().out.splitlines()]
    assert lines == ["", "I'll search Jira.", "", "No status is called that.", "", "Here is the answer."]


def test_live_preview_never_exceeds_the_window(styled_out, monkeypatch):
    long_table = "| A | B |\n|---|---|\n" + "\n".join(f"| {'word ' * 30} | {n} |" for n in range(40))
    console = ui.make_console(force_terminal=True)
    preview = ui._LastLines(ui.ReplyMarkdown(long_table), 20)
    lines = console.render_lines(preview, console.options.update(width=60), pad=False)
    assert len(lines) == 20  # capped by rendered lines, even though each row wraps


@pytest.mark.parametrize(
    "text, finished, rest",
    [
        ("Para one.\n\nPara tw", "Para one.\n\n", "Para tw"),
        ("Para one.\n\nPara two.\n\n- a\n- b", "Para one.\n\nPara two.\n\n", "- a\n- b"),
        ("Still writing", "", "Still writing"),
        ("```\ncode\n\nmore code\n", "", "```\ncode\n\nmore code\n"),  # no split inside code
        ("```\ncode\n\nx\n```\n\nAfter", "```\ncode\n\nx\n```\n\n", "After"),
        ("| a | b |\n|---|---|\n| 1 | 2 |\n", "", "| a | b |\n|---|---|\n| 1 | 2 |\n"),  # table still open
    ],
)
def test_split_finished_blocks(text, finished, rest):
    assert ui.split_finished_blocks(text) == (finished, rest)


def test_finished_blocks_print_once_in_order_while_streaming(styled_out, monkeypatch, capsys):
    shown = []
    monkeypatch.setattr(ui.Reply, "_show", lambda self, renderable: shown.append(renderable))
    monkeypatch.setattr(ui.Reply, "_stop", lambda self: None)
    answer = "First paragraph.\n\nSecond paragraph.\n\n1. one\n2. two\n\nLast line."
    with ui.reply() as reply:
        for i in range(0, len(answer), 5):
            reply.write(answer[i:i + 5])
    lines = [re.sub(r"\x1b\[[0-9;]*m", "", l).rstrip() for l in capsys.readouterr().out.splitlines()]
    text = [l for l in lines if l.strip()]
    assert text == ["First paragraph.", "Second paragraph.", " 1 one", " 2 two", "Last line."]
    assert lines.count("") == 4  # one blank line before each block
    for part in ("First paragraph.", "Second paragraph."):
        assert sum(part in l for l in lines) == 1  # printed once, never redrawn
