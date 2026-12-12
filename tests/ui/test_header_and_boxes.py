"""The header bar, boxes and redrawing the screen."""


import pytest
from rich.text import Text  # noqa: E402
from ui_helpers import OPTIONS, keys, rgb, screen_lines  # noqa: F401

from harness import __main__ as cli
from harness import theme as themes
from harness import ui


def test_header_bar_has_profile_left_and_path_right():
    rows = screen_lines(ui.header_bar("Software Engineering", "/workspace", 80), 80, 2)
    assert rows[0].startswith(" QA Harness: Software Engineering ") and rows[0].endswith("Path: /workspace ")
    assert len(rows[0]) == 80
    assert rows[1].strip() == ""  # one row: the border is an underline on the text row itself


def test_header_bar_shortens_a_long_path_from_the_left():
    path = "/workspace/.claude/worktrees/" + "x" * 80
    row = screen_lines(ui.header_bar("Quality Assurance", path, 70), 70, 1)[0]
    assert len(row) == 70 and "Path: …" in row and row.endswith("x ")


def test_header_bottom_border_is_a_thin_underline_in_the_box_border_blue(tty, capsys):
    ui.screen.console.print(ui.header_bar("Software Engineering", "/w", 60))
    err = capsys.readouterr().err
    assert err.count("\n") == 1  # a single row: no gap between text and border
    assert f"\x1b[58;2;{rgb('border')}m" in err  # underline colour = the boxes' border colour
    assert f"1;4;38;2;{rgb('strong')}m QA Harness: Software Engineering" in err  # strong text, underlined (4)
    assert ui.current_theme().styles["header.border"] == ui.current_theme().styles["box.border"]


def test_show_info_clears_screen_and_scrollback_every_time(tty, capsys):
    ui.set_header("Software Engineering", "/workspace")
    ui.info("persona", "x", "Working with", "Software Engineering")
    ui.show_info()
    err = capsys.readouterr().err
    assert err.startswith("\x1b[H\x1b[2J\x1b[3J")  # screen and scrollback cleared
    assert err.index("QA Harness: Software Engineering") < err.index("Session") < err.index("Working with")
    ui.set_header("Quality Assurance", "/workspace")  # e.g. after /use
    ui.info("persona", "x", "Working with", "Quality Assurance")
    ui.show_info()
    err = capsys.readouterr().err
    assert err.startswith("\x1b[H\x1b[2J\x1b[3J") and err.count("QA Harness:") == 1  # one banner, not two
    assert "Software Engineering" not in err


def test_box_title_box_is_joined_on_top(tmp_path):
    ui.use_theme(themes.default())
    rows = [r.rstrip() for r in screen_lines(ui.Boxed(Text("hello world, a longer line"), "Session"), 60, 10) if r.strip()]
    assert rows[0] == "╭─────────╮"  # flush with the left edge
    assert rows[1] == "│ Session │"  # the title sits on top of the box
    assert rows[2].startswith("├─────────┴─") and rows[2].endswith("┐")  # shared edge: no gap, no double line
    assert rows[-1].startswith("╰") and rows[-1].endswith("╯")
    assert len(rows[2]) == len(rows[-1])


def test_box_title_is_white_with_no_background(tty, capsys):
    ui.screen.console.print(ui.Boxed(Text("hello"), "Session"))
    lines = capsys.readouterr().err.splitlines()
    assert f"38;2;{rgb('strong')}m╭" in lines[0]  # title border in the strong colour
    assert f"1;38;2;{rgb('strong')}m Session " in lines[1]
    assert "48;2" not in lines[0] + lines[1]  # no background
    assert f"38;2;{rgb('border')}m" in lines[2].split("┴", 1)[1]  # the box's border colour


def test_box_shape_is_configurable(tmp_path):
    path = tmp_path / "t.yaml"
    path.write_text("box: rounded\n", encoding="utf-8")
    assert themes.load(str(path), env={}).box is __import__("rich.box").box.ROUNDED
    path.write_text("box: wobbly\n", encoding="utf-8")
    warnings = []
    assert themes.load(str(path), env={}, warn=warnings.append).box is themes.ROUNDED_BOTTOM  # default
    assert "isn't a box style" in warnings[0]


def test_plain_mode_has_no_header(capsys):
    ui.set_header("Software Engineering", "/workspace")
    ui.show_info()
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize(
    "raw, keys",
    [
        ("\x1b[B\r", ["\x1b[B", "\r"]),  # down + Enter in one burst
        ("\x1b[A\x1b[A", ["\x1b[A", "\x1b[A"]),
        ("j2", ["j", "2"]),
        ("\x1b", ["\x1b"]),  # lone Esc
        ("\r\n", ["\r"]),
    ],
)
def test_split_keys(raw, keys):
    assert ui.split_keys(raw) == keys


def test_header_bar_without_a_profile_shows_just_the_title():
    row = screen_lines(ui.header_bar(None, "/workspace", 60), 60, 2)[0]
    assert row.startswith(" QA Harness ") and "QA Harness:" not in row and row.endswith("Path: /workspace ")


def test_header_text_is_white(tty, capsys):
    ui.screen.console.print(ui.header_bar("Software Engineering", "/w", 60))
    err = capsys.readouterr().err
    assert f"38;2;{rgb('strong')}m QA Harness: Software Engineering" in err and f"38;2;{rgb('strong')}mPath: /w" in err


def test_persona_selection_is_a_full_screen_with_the_header(tty, no_raw_mode, capsys):
    assert ui.pick(OPTIONS, read=keys("enter"), header_path="/workspace") == "qa"
    err = capsys.readouterr().err
    assert "\x1b[?1049h" in err and "\x1b[?1049l" in err  # alternate screen: redrawn on resize, left cleanly
    assert " QA Harness " in err and "Path: /workspace" in err and "QA Harness:" not in err
    assert "What is your role?" in err


def test_full_screen_picker_follows_the_window_size(tty, no_raw_mode, monkeypatch):
    sizes = []
    real = ui.header_bar
    monkeypatch.setattr(ui.components.header, "header_bar", lambda p, path, width: sizes.append(width) or real(p, path, width))
    monkeypatch.setattr(type(ui.screen.console), "size", property(lambda self: __import__("rich.console").console.ConsoleDimensions(70 if len(sizes) < 2 else 50, 20)))
    ui.pick(OPTIONS, read=keys("down", "enter"), header_path="/w")
    assert 70 in sizes and 50 in sizes  # each redraw uses the current width


def test_plain_persona_selection_has_no_header(monkeypatch, capsys):
    monkeypatch.setattr("builtins.input", lambda _p="": "1")
    assert cli.choose_persona("/workspace") == "qa"
    assert "QA Harness" not in capsys.readouterr().err


def test_bare_use_opens_the_picker_and_cancel_redraws_the_view(monkeypatch):
    calls = []
    monkeypatch.setattr(cli, "choose_persona", lambda path=None: calls.append(("picker", path)) or None)
    monkeypatch.setattr(ui, "redraw_last_view", lambda: calls.append("redraw"))
    lines = iter(["/use", "/exit"])
    monkeypatch.setattr(ui, "ask_prompt", lambda: next(lines))
    cli.converse(agent=None, make_agent=lambda p: calls.append(("make", p)), path="/workspace")
    assert calls == [("picker", "/workspace"), "redraw"]


def test_use_switch_shows_the_loading_screen_then_one_fresh_view(monkeypatch):
    calls = []
    from contextlib import contextmanager

    @contextmanager
    def fake_loading(enabled=True):
        calls.append("loading")
        yield lambda detail: calls.append(detail)

    monkeypatch.setattr(ui, "loading", fake_loading)
    monkeypatch.setattr(ui, "show_info", lambda: calls.append("view"))
    monkeypatch.setattr(cli, "choose_persona", lambda path=None: "dev")
    lines = iter(["/use", "/exit"])
    monkeypatch.setattr(ui, "ask_prompt", lambda: next(lines))
    cli.converse(agent=None, make_agent=lambda p: calls.append(("make", p)), path="/w")
    assert calls == ["loading", "Switching to Software Engineering", ("make", "dev"), "view"]


def test_box_content_follows_the_shared_edge():
    ui.use_theme(themes.default())
    rows = [r.rstrip() for r in screen_lines(ui.Boxed(Text("hello world, a longer line"), "Session"), 60, 10)]
    assert rows[3].startswith("│") and rows[3].strip("│ ") == ""  # the box's top padding row
    assert "hello world" in rows[4]


def test_session_rows_survive_a_role_switch(tty, capsys):
    ui.info("mcp", None, "Connected to", "Jira", keep=True)
    ui.info("bash", "x", "Terminal commands", "ask first", keep=True)
    ui.info("persona", "x", "Working with", "Quality Assurance")
    ui.set_header("Quality Assurance", "/w")
    ui.show_info()
    capsys.readouterr()
    ui.info("persona", "x", "Working with", "Software Engineering")  # what /use queues
    ui.set_header("Software Engineering", "/w")
    ui.show_info()
    err = capsys.readouterr().err
    assert "Connected to" in err and "Terminal commands" in err and "Software Engineering" in err
    assert "Quality Assurance" not in err


def test_session_box_has_switch_role_and_no_project_folder(tty, monkeypatch, capsys):
    monkeypatch.setattr(cli, "build_toolbox", lambda: None)
    monkeypatch.setattr(cli, "build_shell_tools", lambda: None)
    files = cli.build_file_tools()
    monkeypatch.setattr(cli, "build_file_tools", lambda protect=(): files)
    cli.start_tools(cli.parse_args(["dev"]))
    cli.new_agent("dev", files=files)
    ui.show_info()
    err = capsys.readouterr().err
    assert "Switch role" in err and "type /use" in err and "/use qa" in err
    assert "Project folder" not in err  # the folder is in the header bar


def test_plain_output_still_reports_the_project_folder(monkeypatch, capsys):
    monkeypatch.setattr(cli, "build_toolbox", lambda: None)
    monkeypatch.setattr(cli, "build_shell_tools", lambda: None)
    cli.start_tools(cli.parse_args(["dev"]))
    assert "[files] root:" in capsys.readouterr().err


def test_exit_clears_the_terminal(tty, monkeypatch, capsys):
    monkeypatch.setattr(cli, "new_agent", lambda *a, **k: object())
    monkeypatch.setattr(ui, "ask_prompt", lambda: "/exit")
    cli.session(cli.parse_args(["dev"]), "dev", False, "", None)
    assert capsys.readouterr().err.endswith("\x1b[H\x1b[2J\x1b[3J")  # screen and scrollback cleared


def test_plain_exit_does_not_clear(monkeypatch, capsys):
    monkeypatch.setattr(cli, "new_agent", lambda *a, **k: object())
    monkeypatch.setattr(ui, "ask_prompt", lambda: "/exit")
    cli.session(cli.parse_args(["dev"]), "dev", False, "", None)
    assert "\x1b[2J" not in capsys.readouterr().err


def test_plain_header_has_no_underline_colour_code(capsys):
    ui.screen.console.print(ui.header_bar("Software Engineering", "/w", 60))
    assert "\x1b[58" not in capsys.readouterr().err
