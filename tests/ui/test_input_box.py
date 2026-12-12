"""The input box: layout, typing, wrapping, history."""


import pytest
from prompt_toolkit.output import DummyOutput  # noqa: E402
from ui_helpers import PAL, plain_lines, run_box, wrapped  # noqa: F401

from harness import theme as themes
from harness import (
    ui,
)


def test_plain_prompt_is_unchanged(monkeypatch):
    seen = []
    monkeypatch.setattr("builtins.input", lambda prompt="": seen.append(prompt) or "hi")
    assert ui.ask_prompt() == "hi" and seen == ["\n> "]


def test_input_box_has_the_tip_as_a_header_and_a_divider():
    ui.use_theme(themes.default())
    above, row, below = ui.input_box(80)
    lines = [t.plain for t in above] + [row.plain] + [t.plain for t in below]
    from rich.cells import cell_len

    assert lines[0].startswith("┌") and lines[0].endswith("┐")
    assert lines[1].startswith("│ 💡 Type your request and press Enter · /exit to quit") and lines[1].endswith("│")
    assert lines[2].startswith("├") and lines[2].endswith("┤")  # the dividing line
    assert lines[3] == " " * 79 + "│"  # the input row: the prompt draws its left border
    assert lines[4].startswith("╰") and lines[4].endswith("╯")
    assert {cell_len(l) for l in lines} == {80}  # full width, edges line up


def test_input_box_without_a_tip(tmp_path):
    path = tmp_path / "t.yaml"
    path.write_text("text:\n  prompt_hint: ''\n", encoding="utf-8")
    ui.use_theme(themes.load(str(path), env={}))
    above, row, below = ui.input_box(60)
    assert len(above) == 1 and len(below) == 1  # just the top edge, no header or divider


@pytest.mark.parametrize("total, expected", [(200, 60), (100, 60), (70, 60), (50, 50)])
def test_input_box_is_narrow(total, expected):
    ui.use_theme(themes.default())
    assert ui.input_box_width(total) == expected  # fits the tip (min 60), never wider than the window


def test_long_tip_widens_the_box_up_to_the_bubble_width(tmp_path):
    path = tmp_path / "t.yaml"
    path.write_text("text:\n  prompt_hint: '" + "word " * 30 + "'\n", encoding="utf-8")
    ui.use_theme(themes.load(str(path), env={}))
    assert ui.input_box_width(100) == 80  # capped at 80% of the window


def test_input_box_returns_what_was_typed():
    assert run_box("find tickets\r") == "find tickets"


def test_input_box_editing_keys():
    assert run_box("find tickets\x1b[D" * 1 + "\x1b[D" * 6 + "all \r") == "find all tickets"  # ← then insert


def test_input_box_history():
    run_box("first request\r")
    assert run_box("\x1b[A\r") == "first request"  # ↑ brings it back


def test_ctrl_d_on_an_empty_box_means_leave():
    with pytest.raises(EOFError):
        run_box("\x04")
    assert run_box("ab\x1b[D\x04\r") == "a"  # with text, Ctrl-D deletes like Delete


def test_ctrl_c_in_the_box():
    with pytest.raises(KeyboardInterrupt):
        run_box("abc\x03")


def test_typing_area_wraps_inside_the_box():
    app = ui.input_app(60, input=None, output=DummyOutput())
    typing = app.layout.current_window
    assert typing.wrap_lines() is True  # wraps instead of running past the border
    assert typing.preferred_width(200).preferred == 56  # between "│ " and " │" of a 60-column box


def test_wrapped_lines_indent_under_the_text():
    app = ui.input_app(60, input=None, output=DummyOutput())
    prefix = app.layout.current_window.get_line_prefix
    first = "".join(text for _style, text in prefix(0, 0))
    wrapped = "".join(text for _style, text in prefix(0, 1))
    from rich.cells import cell_len

    assert first == "💬 ❯ " and wrapped == " " * cell_len("💬 ❯ ")  # the emoji is 2 columns: indent matches


def test_input_box_uses_the_theme_colours():
    assert ui.pt_style("input.border") == f"fg:{PAL['border']}"
    assert ui.pt_style("prompt.label") == f"fg:{PAL['accent']} bold"
    header = ui.pt_fragments(ui.input_box(60)[0][1])
    assert (f"fg:{PAL['tip']} bold", "💡") in header  # the tip icon


def test_ask_prompt_uses_the_input_box(tty, monkeypatch):
    monkeypatch.setattr(ui.components.input_box, "read_in_box", lambda: "hello")
    assert ui.ask_prompt() == "hello"


def test_user_message_bubble_after_the_box(tty, capsys):
    ui.show_user_message("Can you find tickets?")
    err = capsys.readouterr().err
    assert "\x1b[J" not in err  # the box erased itself: nothing to clear by hand
    lines = [l for l in plain_lines(err) if l.strip()]
    assert lines[0].startswith("┌─ 💬 You ─") and lines[1] == "│ Can you find tickets? │"


def test_tip_has_no_use_note():
    header = "".join(text for _style, text in ui.pt_fragments(ui.input_box(80)[0][1]))
    assert "Type your request and press Enter · /exit to quit" in header and "/use" not in header


@pytest.mark.parametrize("width", [20, 33, 50])
def test_word_wrap_never_splits_a_word_or_starts_a_line_with_a_space(width):
    text = "Can you please find any tickets that are ready for refinement in the STOS project?"
    lines = wrapped(text, width)
    words = set(text.split())
    for line in lines:
        assert not line.startswith(" ")  # no line starts with a space
        for word in line.split():
            assert word in words  # every word on screen is whole
    assert " ".join(" ".join(lines).split()) == text  # nothing lost or reordered


def test_word_longer_than_a_line_is_split():
    lines = wrapped("see " + "x" * 30, 12)
    assert lines[0] == "see " + "x" * 8 and lines[1] == "x" * 12  # too long for any line: split where it is


def test_cursor_mapping_survives_the_padding():
    text = "aaaa bbbb cccc"
    padding = ui.word_wrap_padding(text, 6, cwidth=lambda ch: 1)
    assert padding  # some words moved to the next line
    assert run_box(text + "\x1b[D" * 5 + "X\r", width=16) == "aaaa bbbbX cccc"  # editing lands in the right place


def test_bubble_icons_can_be_turned_off(tmp_path, tty, capsys):
    path = tmp_path / "t.yaml"
    path.write_text("symbols:\n  bubble_user_icon: ''\n  bubble_agent_icon: ''\n", encoding="utf-8")
    ui.use_theme(themes.load(str(path), env={}))
    ui.screen.console = ui.make_console(force_terminal=True)
    ui.show_user_message("hi")
    assert "┌─ You ─" in plain_lines(capsys.readouterr().err)[1]
    assert ui.Reply("Quality Assurance")._bubble_title() == "Quality Assurance"


def _box_on(columns):
    """An input box drawn on a fake terminal `columns` wide; returns (app, size, written)."""
    import asyncio
    import io

    from prompt_toolkit.data_structures import Size
    from prompt_toolkit.input import create_pipe_input
    from prompt_toolkit.output.vt100 import Vt100_Output

    size = [Size(rows=30, columns=columns)]
    written = io.StringIO()
    output = Vt100_Output(written, lambda: size[0], term="xterm-256color")

    async def run(resize_to):
        with create_pipe_input() as pipe:
            app = ui.input_app(input=pipe, output=output)
            task = asyncio.ensure_future(app.run_async())
            await asyncio.sleep(0.1)
            before = written.getvalue()
            written.seek(0), written.truncate()
            size[0] = Size(rows=30, columns=resize_to)
            app._on_resize()  # what prompt_toolkit's SIGWINCH handler calls
            await asyncio.sleep(0.1)
            after = written.getvalue()
            app.exit(result="")
            await task
            return before, after

    return lambda resize_to: asyncio.run(run(resize_to))


def _box_rows(written):
    """The box's rows as plain text (escape codes removed), from what was written after the last erase."""
    import re

    plain = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", written.split("\x1b[J")[-1])
    return [row for row in plain.split("\r\n") if row.strip()]


def test_box_follows_the_window_width():
    from rich.cells import cell_len

    ui.use_theme(themes.default())
    before, after = _box_on(120)(45)
    assert {cell_len(row) for row in _box_rows(before)} == {60}  # the narrow box (fits the tip)
    assert {cell_len(row) for row in _box_rows(after)} == {45}  # redrawn to fit the narrower window


def test_resizing_narrower_than_the_box_erases_the_rewrapped_rows():
    ui.use_theme(themes.default())
    _before, after = _box_on(120)(50)
    # The box was 60 wide: the terminal re-wraps its top edge, tip and divider
    # (rows 1-3 above the typing row) into two rows each, so move up 3 more
    # before prompt_toolkit's own erase (4 rows: back to the blank top row).
    assert after.startswith("\x1b[3A\x1b[7D\x1b[4A\x1b[J")

