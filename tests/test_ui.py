import pytest

from harness import __main__ as cli
from harness import theme as themes
from harness import ui


@pytest.fixture(autouse=True)
def reset_ui(monkeypatch):
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.delenv("TERM", raising=False)
    yield
    ui._plain = ui._painted = False
    ui.use_theme(themes.default())


@pytest.fixture
def tty(monkeypatch):
    """Pretend stderr is a colour terminal."""
    monkeypatch.setattr(ui, "console", ui.make_console(force_terminal=True))


class Stdout:
    """What the harness wrote to stdout so far (pytest's capsys)."""

    def __init__(self, capsys):
        self._capsys, self._seen = capsys, ""

    def getvalue(self):
        self._seen += self._capsys.readouterr().out
        return self._seen


@pytest.fixture
def terminal(monkeypatch, capsys):
    """Pretend stdout and stderr are both terminals. (Patching sys.stdout itself
    doesn't work: pytest's capture swaps it back between setup and the test.)"""
    monkeypatch.setattr(ui, "_isatty", lambda stream: True)
    monkeypatch.setattr(ui, "console", ui.make_console(force_terminal=True))
    return Stdout(capsys)


def test_status_has_no_escape_codes_when_not_a_terminal(capsys):
    ui.status("error", "boom")
    assert capsys.readouterr().err == "[error] boom\n"


def test_status_colours_the_tag_with_the_theme(tty, capsys):
    ui.status("error", "boom")
    err = capsys.readouterr().err
    assert "\x1b[1;38;2;255;122;122m[error]" in err  # bold + palette "error" (#ff7a7a)
    assert "boom" in err


def test_unknown_tags_use_the_generic_tag_style(tty, capsys):
    ui.status("whatever", "x")
    assert "\x1b[1;38;2;95;215;255m[whatever]" in capsys.readouterr().err  # bold accent


def test_plain_turns_colour_off_even_in_a_terminal(tty, capsys):
    ui.set_plain()
    ui.console = ui.make_console(force_terminal=True)
    ui.status("error", "boom")
    assert capsys.readouterr().err == "[error] boom\n"


def test_no_color_env_drops_colour(monkeypatch, capsys):
    monkeypatch.setenv("NO_COLOR", "1")
    ui.console = ui.make_console(force_terminal=True)
    ui.status("error", "boom")
    err = capsys.readouterr().err
    assert "38;" not in err and "[error]" in err and "boom" in err  # bold may stay: no-color.org allows it


def test_brackets_in_messages_are_not_rich_markup(tty, capsys):
    ui.status("skills", "available: ['bold', '/red']")
    assert "available: ['bold', '/red']" in capsys.readouterr().err


def test_long_status_lines_are_not_wrapped(capsys):
    path = "/very/long/" + "x" * 200
    ui.status("files", f"root: {path}")
    assert capsys.readouterr().err == f"[files] root: {path}\n"




def test_plain_flag_is_accepted():
    assert cli.parse_args(["qa", "--plain"]).plain is True


def test_theme_flag_is_accepted():
    assert cli.parse_args(["qa", "--theme", "deep-blue"]).theme == "deep-blue"


# --- window colours ---------------------------------------------------------


def test_paint_sets_and_restores_the_window_colours(terminal):
    assert ui.paint_terminal() is True
    assert terminal.getvalue() == "\x1b]10;#a9d6ff\x07\x1b]11;#0a1f44\x07\x1b]12;#ffffff\x07"
    ui.restore_terminal()
    assert terminal.getvalue().endswith("\x1b]110\x07\x1b]111\x07\x1b]112\x07")


def test_painted_window_uses_the_theme_text_colour(terminal):
    ui.paint_terminal()
    assert ui.console.style == "#a9d6ff"


def test_no_paint_when_not_a_terminal(capsys):
    assert ui.paint_terminal() is False
    assert "\x1b]" not in capsys.readouterr().out


def test_no_paint_with_plain(terminal):
    ui.set_plain()
    assert ui.paint_terminal() is False
    assert terminal.getvalue() == ""


def test_no_paint_when_the_theme_leaves_the_terminal_alone(terminal):
    ui.use_theme(themes.build({"terminal": None}, source="t.yaml"))
    ui.console = ui.make_console(force_terminal=True)
    assert ui.paint_terminal() is False


def test_restore_does_nothing_if_never_painted(terminal):
    ui.restore_terminal()
    assert terminal.getvalue() == ""


def test_theme_from_dotenv_is_applied(monkeypatch, tmp_path):
    """QA_HARNESS_THEME may come from .env, so the theme is loaded after load_dotenv()."""
    theme_file = tmp_path / "t.yaml"
    theme_file.write_text("styles:\n  status.tag: green\n", encoding="utf-8")
    monkeypatch.delenv(themes.ENV_VAR, raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(cli, "load_dotenv", lambda: monkeypatch.setenv(themes.ENV_VAR, str(theme_file)))
    with pytest.raises(SystemExit):  # stops at the missing API key, after the theme is set
        cli.main(["qa"])
    assert ui.current_theme().styles["status.tag"] == "green"


# --- approvals -----------------------------------------------------------------

from harness.approval import ask_in_terminal  # noqa: E402
from harness.describe import describe  # noqa: E402

STOS_9 = ("jira__jira_update_issue", {"issue_key": "STOS-9", "fields": '{"issuetype": {"name": "Bug"}}'})


def answers(monkeypatch, *typed):
    queue = list(typed)
    monkeypatch.setattr("builtins.input", lambda _prompt="": queue.pop(0))


def test_styled_approval_reads_naturally(tty, monkeypatch, capsys):
    answers(monkeypatch, "y")
    assert ask_in_terminal(*STOS_9) is True
    err = capsys.readouterr().err
    assert "Update STOS-9" in err and "Issue type" in err and "Bug" in err and "Jira" in err
    assert "issue_key" not in err and "{" not in err  # no raw JSON unless asked


def test_details_show_the_raw_call_then_ask_again(tty, monkeypatch, capsys):
    answers(monkeypatch, "d", "n")
    assert ask_in_terminal(*STOS_9) is False
    assert "issue_key" in capsys.readouterr().err


@pytest.mark.parametrize("typed, expected", [("y", False), ("Y", False), ("yes", True), (" YES ", True), ("", False)])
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
    assert "[approve] Update STOS-9 in Jira" in err and '"issue_key": "STOS-9"' in err


def test_dangerous_box_uses_the_danger_style(tty):
    box = ui._approval_box(describe("jira__jira_delete_issue", {"issue_key": "A-1"}))
    assert box.border_style == "approval.danger.border"


# --- persona picker ------------------------------------------------------------------


def keys(*names):
    queue = list(names)
    return lambda: queue.pop(0)


@pytest.fixture
def no_raw_mode(monkeypatch):
    """pick() without touching the real terminal's mode."""
    from contextlib import contextmanager

    @contextmanager
    def fake():
        yield lambda: "cancel"

    monkeypatch.setattr(ui, "_single_keys", fake)


OPTIONS = [("qa", "QA Refinement Agent"), ("dev", "Developer Agent")]


@pytest.mark.parametrize(
    "pressed, chosen",
    [
        (["enter"], "qa"),
        (["down", "enter"], "dev"),
        (["down", "down", "enter"], "qa"),  # wraps around
        (["up", "enter"], "dev"),
        (["2"], "dev"),
        (["9", "1"], "qa"),  # out-of-range digits are ignored
        (["", "enter"], "qa"),  # unknown keys are ignored
        (["cancel"], None),
    ],
)
def test_picker_keys(tty, no_raw_mode, pressed, chosen):
    assert ui.pick(OPTIONS, read=keys(*pressed)) == chosen


def test_picker_shows_a_box_with_a_blinking_pointer(tty, no_raw_mode, capsys):
    ui.pick(OPTIONS, read=keys("enter"))
    err = capsys.readouterr().err
    assert "Who would you like to work with?" in err and "❯" in err and "\x1b[1;5;38;2;255;255;255m❯" in err  # bold + blink (5) + white pointer


@pytest.mark.parametrize(
    "raw, key",
    [("\x1b[A", "up"), ("\x1bOB", "down"), ("k", "up"), ("j", "down"), ("\r", "enter"), ("\n", "enter"),
     ("\x1b", "cancel"), ("\x03", "cancel"), ("\x04", "cancel"), ("2", "2"), ("x", ""), ("12", "")],
)
def test_decode_key(raw, key):
    assert ui.decode_key(raw) == key


@pytest.mark.parametrize(
    "first, second, key",
    [("\xe0", "H", "up"), ("\xe0", "P", "down"), ("\x00", "H", "up"), ("\xe0", "K", ""),
     ("\r", "", "enter"), ("\x03", "", "cancel"), ("\x1b", "", "cancel"), ("1", "", "1")],
)
def test_decode_windows_key(first, second, key):
    assert ui.decode_windows_key(first, second) == key


def test_no_picker_when_plain_or_not_a_keyboard(monkeypatch):
    assert ui.can_pick() is False  # pytest: stderr and stdin aren't terminals


def test_choose_persona_uses_the_picker_when_possible(monkeypatch):
    monkeypatch.setattr(ui, "can_pick", lambda: True)
    monkeypatch.setattr(ui, "pick", lambda options: options[1][0])
    assert cli.choose_persona() == "dev"


# --- prompt -------------------------------------------------------------------------


def test_styled_prompt_tells_the_user_what_to_do(tty, monkeypatch, capsys):
    answers(monkeypatch, "hello")
    assert ui.ask_prompt() == "hello"
    err = capsys.readouterr().err
    assert "Type your request and press Enter" in err and "You ❯" in err


def test_plain_prompt_is_unchanged(monkeypatch):
    seen = []
    monkeypatch.setattr("builtins.input", lambda prompt="": seen.append(prompt) or "hi")
    assert ui.ask_prompt() == "hi" and seen == ["\n> "]


# --- welcome panel ----------------------------------------------------------------------


def test_plain_info_prints_the_old_status_lines(capsys):
    ui.info("files", "root: /p", "Project folder", "/p")
    ui.info("mcp", None, "Connected to", "Jira")  # styled-only row
    ui.show_info()
    assert capsys.readouterr().err == "[files] root: /p\n"


def test_styled_info_is_one_panel_without_technical_rows(tty, capsys):
    ui.info("persona", "x", "Working with", "QA Refinement Agent")
    ui.info("mcp", "server logs: /logs", "Server logs", "/logs", technical=True)
    ui.show_info()
    err = capsys.readouterr().err
    assert "QA Harness" in err and "Working with" in err and "QA Refinement Agent" in err
    assert "/logs" not in err


def test_verbose_shows_technical_rows(tty, capsys):
    ui.set_verbose()
    ui.console = ui.make_console(force_terminal=True)
    ui.info("mcp", "server logs: /logs", "Server logs", "/logs", technical=True)
    ui.show_info()
    ui.set_verbose(False)
    assert "/logs" in capsys.readouterr().err


# --- answers and spinner -------------------------------------------------------------------


@pytest.fixture
def styled_out(tty, monkeypatch):
    monkeypatch.setattr(ui, "out", ui.make_console(force_terminal=True, stderr=False))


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
            seen.append(ui._reply._live is not None)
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


# --- loading screen -----------------------------------------------------------------

from rich.console import Console  # noqa: E402
from rich.screen import Screen  # noqa: E402


def screen_lines(renderable, width, height):
    """What the renderable looks like on a width x height screen, as text rows."""
    console = Console(width=width, height=height, theme=themes.default().rich(), color_system=None)
    rows = console.render_lines(renderable, console.options.update(height=height), pad=True)
    return ["".join(segment.text for segment in row) for row in rows]


@pytest.mark.parametrize("width, height", [(80, 24), (120, 40), (50, 11)])
def test_loading_screen_is_centred_both_ways(width, height):
    rows = screen_lines(Screen(ui.loading_screen(height=height)), width, height)  # as Live shows it
    assert len(rows) == height
    [index] = [i for i, row in enumerate(rows) if "Loading QA Harness..." in row]
    assert abs(index - (height - 1) / 2) <= 1  # vertically centred
    row = rows[index]
    left, right = len(row) - len(row.lstrip()), len(row) - len(row.rstrip())
    assert abs(left - right) <= 2  # horizontally centred


def test_loading_screen_detail_is_centred_under_the_message():
    rows = screen_lines(Screen(ui.loading_screen("Connecting to your tools", height=24)), 80, 24)
    message = next(i for i, r in enumerate(rows) if "Loading QA Harness..." in r)
    detail = next(i for i, r in enumerate(rows) if "Connecting to your tools" in r)
    assert detail == message + 2
    row = rows[detail]
    assert abs((len(row) - len(row.lstrip())) - (len(row) - len(row.rstrip()))) <= 1


def test_loading_uses_the_alternate_screen_and_updates_the_detail(terminal, monkeypatch, capsys):
    monkeypatch.setattr(ui, "LOADING_MIN_SECONDS", 0)
    with ui.loading() as step:
        step("Connecting to your tools")
        import time

        time.sleep(0.2)  # let Live refresh once with the new detail
    err = capsys.readouterr().err
    assert "\x1b[?1049h" in err and "\x1b[?1049l" in err  # entered and left the alternate screen
    assert "Loading QA Harness..." in err and "Connecting to your tools" in err


@pytest.mark.parametrize("setup", ["plain", "not_a_terminal", "disabled"])
def test_loading_is_a_no_op_when_not_interactive(setup, monkeypatch, capsys):
    if setup == "plain":
        ui.set_plain()
    enabled = setup != "disabled"
    if setup == "disabled":
        monkeypatch.setattr(ui, "_isatty", lambda stream: True)
        ui.console = ui.make_console(force_terminal=True)
    with ui.loading(enabled=enabled) as step:
        step("anything")
    captured = capsys.readouterr()
    assert captured.err == "" and captured.out == ""


def test_loading_wording_comes_from_the_theme(tmp_path):
    path = tmp_path / "t.yaml"
    path.write_text("text:\n  loading: 'Starting up...'\n", encoding="utf-8")
    ui.use_theme(themes.load(str(path), env={}))
    assert any("Starting up..." in row for row in screen_lines(ui.loading_screen(), 60, 10))


def test_one_shot_runs_never_show_the_loading_screen(monkeypatch):
    seen = []
    real = ui.loading

    def spy(enabled=True):
        seen.append(enabled)
        return real(enabled=enabled)

    monkeypatch.setattr(ui, "loading", spy)
    monkeypatch.setattr(cli, "build_toolbox", lambda: None)
    monkeypatch.setattr(cli, "build_shell_tools", lambda: None)
    monkeypatch.setattr(cli, "new_agent", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("stop")))
    args = cli.parse_args(["dev", "-p", "hi"])
    with pytest.raises(RuntimeError):
        cli.session(args, "dev", True, "hi", None)
    assert seen == [False]


def test_without_a_height_rich_screen_would_not_centre_vertically():
    """Documents why loading() passes the height: inside Rich's Screen the
    content doesn't get the screen height, so it sits on the top row."""
    rows = screen_lines(Screen(ui.loading_screen()), 80, 24)
    assert "Loading QA Harness..." in rows[0]


@pytest.mark.parametrize(
    "template, expected",
    [
        ("Getting the {persona} ready", "Getting the Developer Agent ready"),
        ("Briefing {persona} for {project}", "Briefing Developer Agent for {project}"),  # unknown kept
        ("Almost there {", "Almost there {"),  # stray brace shown as typed
        ("Step {0}", "Step {0}"),
        ("No placeholders", "No placeholders"),
    ],
)
def test_wording_placeholders_never_crash(tmp_path, template, expected):
    path = tmp_path / "t.yaml"
    path.write_text(f"text:\n  loading_agent: {template!r}\n", encoding="utf-8")
    ui.use_theme(themes.load(str(path), env={}))
    assert ui.wording("loading_agent", persona="Developer Agent") == expected
