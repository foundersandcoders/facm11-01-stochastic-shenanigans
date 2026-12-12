import re
import pytest

from harness import __main__ as cli
from harness import theme as themes
from harness import ui


# Expected colours come from the default theme, by role, so palette changes
# don't break these tests.
_DEFAULT = themes.default()
PAL = _DEFAULT.palette
TERM = _DEFAULT.terminal


def rgb(name):
    """A palette colour as the 'r;g;b' Rich writes in escape codes."""
    from rich.color import Color

    return ";".join(str(c) for c in Color.parse(PAL[name]).get_truecolor())


@pytest.fixture(autouse=True)
def reset_ui(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))  # never touch the real saved theme
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.delenv("TERM", raising=False)
    yield
    ui.screen.plain = ui.screen.painted = False
    ui.screen.kept.clear()
    ui.screen.info.clear()
    ui.use_theme(themes.default())


@pytest.fixture
def tty(monkeypatch):
    """Pretend stderr is a colour terminal."""
    monkeypatch.setattr(ui.screen, "console", ui.make_console(force_terminal=True))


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
    monkeypatch.setattr(ui.term, "_isatty", lambda stream: True)
    monkeypatch.setattr(ui.screen, "console", ui.make_console(force_terminal=True))
    return Stdout(capsys)


def test_status_has_no_escape_codes_when_not_a_terminal(capsys):
    ui.status("error", "boom")
    assert capsys.readouterr().err == "[error] boom\n"


def test_status_colours_the_tag_with_the_theme(tty, capsys):
    ui.status("error", "boom")
    err = capsys.readouterr().err
    assert f"\x1b[1;38;2;{rgb('error')}m[error]" in err  # bold + palette "error"
    assert "boom" in err


def test_unknown_tags_use_the_generic_tag_style(tty, capsys):
    ui.status("whatever", "x")
    assert f"\x1b[1;38;2;{rgb('accent')}m[whatever]" in capsys.readouterr().err  # bold accent


def test_plain_turns_colour_off_even_in_a_terminal(tty, capsys):
    ui.set_plain()
    ui.screen.console = ui.make_console(force_terminal=True)
    ui.status("error", "boom")
    assert capsys.readouterr().err == "[error] boom\n"


def test_no_color_env_drops_colour(monkeypatch, capsys):
    monkeypatch.setenv("NO_COLOR", "1")
    ui.screen.console = ui.make_console(force_terminal=True)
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
    assert terminal.getvalue() == f"\x1b]10;{TERM['foreground']}\x07\x1b]11;{TERM['background']}\x07\x1b]12;{TERM['cursor']}\x07"
    ui.restore_terminal()
    assert terminal.getvalue().endswith("\x1b]110\x07\x1b]111\x07\x1b]112\x07")


def test_painted_window_uses_the_theme_text_colour(terminal):
    ui.paint_terminal()
    assert ui.screen.console.style == PAL["text"]


def test_no_paint_when_not_a_terminal(capsys):
    assert ui.paint_terminal() is False
    assert "\x1b]" not in capsys.readouterr().out


def test_no_paint_with_plain(terminal):
    ui.set_plain()
    assert ui.paint_terminal() is False
    assert terminal.getvalue() == ""


def test_no_paint_when_the_theme_leaves_the_terminal_alone(terminal):
    ui.use_theme(themes.build({"terminal": None}, source="t.yaml"))
    ui.screen.console = ui.make_console(force_terminal=True)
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
    assert box.panel.border_style == "approval.danger.border"
    assert box.label_style == "box.label.danger" and box.tab_style == "box.tab.danger"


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

    monkeypatch.setattr(ui.keys, "_single_keys", fake)


OPTIONS = [("qa", "Quality Assurance"), ("dev", "Software Engineering")]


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
    assert "What is your role?" in err and "❯" in err and f"\x1b[1;5;38;2;{rgb('pointer')}m❯" in err  # bold + blink (5) + the pointer colour


@pytest.mark.parametrize(
    "raw, key",
    [("\x1b[A", "up"), ("\x1bOB", "down"), ("k", "up"), ("j", "down"), ("\r", "enter"), ("\n", "enter"),
     ("\x1b", "cancel"), ("\x03", "cancel"), ("\x04", "cancel"), ("2", "2"), ("x", ""), ("12", "")],
)
def test_decode_key(raw, key):
    assert ui.decode_key(raw) == key


@pytest.mark.parametrize(
    "first, second, key",
    [("\xe0", "H", "up"), ("\xe0", "P", "down"), ("\x00", "H", "up"), ("\xe0", "K", "left"), ("\xe0", "M", "right"),
     ("\r", "", "enter"), ("\x03", "", "cancel"), ("\x1b", "", "cancel"), ("1", "", "1")],
)
def test_decode_windows_key(first, second, key):
    assert ui.decode_windows_key(first, second) == key


def test_no_picker_when_plain_or_not_a_keyboard(monkeypatch):
    assert ui.can_pick() is False  # pytest: stderr and stdin aren't terminals


def test_choose_persona_uses_the_picker_when_possible(monkeypatch):
    monkeypatch.setattr(ui, "can_pick", lambda: True)
    monkeypatch.setattr(ui, "pick", lambda options, header_path=None, **kw: options[1][0])
    assert cli.choose_persona("/workspace") == "dev"


# --- prompt -------------------------------------------------------------------------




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
    ui.info("persona", "x", "Working with", "Quality Assurance")
    ui.info("mcp", "server logs: /logs", "Server logs", "/logs", technical=True)
    ui.show_info()
    err = capsys.readouterr().err
    assert "Session" in err and "Working with" in err and "Quality Assurance" in err
    assert "/logs" not in err


def test_verbose_shows_technical_rows(tty, capsys):
    ui.set_verbose()
    ui.screen.console = ui.make_console(force_terminal=True)
    ui.info("mcp", "server logs: /logs", "Server logs", "/logs", technical=True)
    ui.show_info()
    ui.set_verbose(False)
    assert "/logs" in capsys.readouterr().err


# --- answers and spinner -------------------------------------------------------------------


@pytest.fixture
def styled_out(tty, monkeypatch):
    monkeypatch.setattr(ui.screen, "out", ui.make_console(force_terminal=True, stderr=False))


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


# --- loading screen -----------------------------------------------------------------

from rich.console import Console, Group  # noqa: E402
from rich.screen import Screen  # noqa: E402
from rich.text import Text  # noqa: E402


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
    monkeypatch.setattr(ui.components.loading, "LOADING_MIN_SECONDS", 0)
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
        monkeypatch.setattr(ui.term, "_isatty", lambda stream: True)
        ui.screen.console = ui.make_console(force_terminal=True)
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

    def spy(enabled=True, **kwargs):
        if not kwargs.get("message"):  # the start-up screen, not "Logging off..."
            seen.append(enabled)
        return real(enabled=enabled, **kwargs)

    monkeypatch.setattr(ui, "loading", spy)
    monkeypatch.setattr(cli, "build_toolbox", lambda: None)
    monkeypatch.setattr(cli, "build_shell_tools", lambda: None)
    monkeypatch.setattr(cli, "load_dotenv", lambda: None)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "dummy")
    monkeypatch.setattr(cli, "start_session", lambda *a, **k: None)
    cli.main(["dev", "-p", "hi"])
    assert seen == [False]


def test_loading_screen_comes_before_the_persona_picker(monkeypatch):
    """Interactive start: tools start under the loading screen, then the picker."""
    order = []
    from contextlib import contextmanager

    @contextmanager
    def fake_loading(enabled=True, **kwargs):
        if kwargs.get("message"):  # "Logging off..." at the end
            yield lambda detail: None
            return
        order.append(("loading", enabled))
        yield lambda detail: order.append(("detail", detail))

    monkeypatch.setattr(ui, "loading", fake_loading)
    monkeypatch.setattr(cli, "start_tools", lambda args: order.append("tools") or (None, None, None))
    monkeypatch.setattr(cli, "choose_persona", lambda path=None: order.append("picker"))  # None: user cancelled
    monkeypatch.setattr(cli, "load_dotenv", lambda: None)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "dummy")
    cli.main([])
    assert order == [
        ("loading", True), ("detail", "Checking your settings"), ("detail", "Connecting to your tools"), "tools", "picker",
    ]


def test_without_a_height_rich_screen_would_not_centre_vertically():
    """Documents why loading() passes the height: inside Rich's Screen the
    content doesn't get the screen height, so it sits on the top row."""
    rows = screen_lines(Screen(ui.loading_screen()), 80, 24)
    assert "Loading QA Harness..." in rows[0]


@pytest.mark.parametrize(
    "template, expected",
    [
        ("Getting the {persona} ready", "Getting the Software Engineering ready"),
        ("Briefing {persona} for {project}", "Briefing Software Engineering for {project}"),  # unknown kept
        ("Almost there {", "Almost there {"),  # stray brace shown as typed
        ("Step {0}", "Step {0}"),
        ("No placeholders", "No placeholders"),
    ],
)
def test_wording_placeholders_never_crash(tmp_path, template, expected):
    path = tmp_path / "t.yaml"
    path.write_text(f"text:\n  loading_agent: {template!r}\n", encoding="utf-8")
    ui.use_theme(themes.load(str(path), env={}))
    assert ui.wording("loading_agent", persona="Software Engineering") == expected


# --- terminal hook: shell-drawn first frame ------------------------------------------

import subprocess  # noqa: E402
import time as _time  # noqa: E402
from pathlib import Path  # noqa: E402

from harness import terminal as terminal_cli  # noqa: E402

REPO = Path(__file__).resolve().parent.parent


@pytest.fixture
def no_frame():
    yield
    ui.screen.frame, ui.screen.loading_since = False, None


def test_qa_harness_adopts_the_hook_frame_and_hides_the_variable(monkeypatch, no_frame):
    monkeypatch.setenv(ui.LOADING_SINCE_ENV, "1700000000.5")
    ui.adopt_terminal_frame()
    assert ui.screen.frame is True and ui.screen.loading_since == 1700000000.5
    import os

    assert ui.LOADING_SINCE_ENV not in os.environ  # commands the agent runs never see it


def test_minimum_loading_time_counts_from_terminal_open(terminal, monkeypatch, no_frame):
    slept = []
    monkeypatch.setattr(ui.components.loading.time, "sleep", lambda s: slept.append(s))
    monkeypatch.setenv(ui.LOADING_SINCE_ENV, str(_time.time() - 1.5))  # terminal opened 1.5 s ago
    ui.adopt_terminal_frame()
    with ui.loading():
        pass
    assert 0.3 < slept[-1] <= 0.5  # only the remaining ~0.5 s of the 2 s minimum


def test_an_early_error_leaves_the_hook_frame_first(monkeypatch, capsys, no_frame):
    monkeypatch.setenv(ui.LOADING_SINCE_ENV, str(_time.time()))
    ui.adopt_terminal_frame()
    ui.status("error", "ANTHROPIC_API_KEY is not set.")
    captured = capsys.readouterr()
    assert captured.out == "\x1b[?1049l\x1b[?25h"  # back to the main screen
    assert "[error] ANTHROPIC_API_KEY is not set." in captured.err
    ui.status("error", "again")
    assert capsys.readouterr().out == ""  # only once


def test_plain_mode_leaves_the_hook_frame(monkeypatch, capsys, no_frame):
    monkeypatch.setenv(ui.LOADING_SINCE_ENV, str(_time.time()))
    ui.adopt_terminal_frame()
    with ui.loading():  # not a terminal under pytest: loading is off
        pass
    assert capsys.readouterr().out == "\x1b[?1049l\x1b[?25h"


def test_loading_lines_match_the_loading_screen():
    (w1, line1), (w2, line2) = ui.loading_lines()
    assert "Loading QA Harness..." in line1 and "\x1b[" in line1
    assert "Connecting to your tools" in line2
    rows = screen_lines(Screen(ui.loading_screen("Connecting to your tools", height=30)), 100, 30)
    message_row = next(r for r in rows if "Loading QA Harness..." in r)
    assert len(message_row.strip()) == w1  # same width the shell uses to centre its frame
    assert w2 == len("Connecting to your tools")


def test_terminal_frame_prints_codes_and_two_lines(capsys, monkeypatch):
    monkeypatch.delenv(themes.ENV_VAR, raising=False)
    monkeypatch.setattr(terminal_cli, "load_dotenv", lambda *a, **k: None)  # never load the real .env in tests
    assert terminal_cli.main(["frame"]) == 0
    codes, w1, l1, w2, l2 = capsys.readouterr().out.rstrip("\n").split("\n")
    assert codes == ui.terminal_codes(themes.default())
    assert int(w1) > 0 and "Loading QA Harness..." in l1
    assert int(w2) == len("Connecting to your tools") and "Connecting" in l2


def test_terminal_reset_and_bad_mode(capsys):
    assert terminal_cli.main(["reset"]) == 0
    assert capsys.readouterr().out == "\x1b]110\x07\x1b]111\x07\x1b]112\x07"
    assert terminal_cli.main(["nope"]) == 2


def test_hook_does_nothing_in_non_interactive_shells():
    """Scripts, CI and agents' commands never get colours or an auto-started qa_harness."""
    result = subprocess.run(
        ["bash", "-c", f". {REPO}/scripts/terminal-theme.sh; echo done"],
        capture_output=True, text=True, cwd=REPO, timeout=30,
    )
    assert result.stdout == "done\n" and result.stderr == ""



# --- header bar and boxes ------------------------------------------------------------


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



# --- confirm before leaving ------------------------------------------------------------


class Chatty:
    def __init__(self, messages):
        self.messages = messages


def run_converse(monkeypatch, agent, *lines):
    queue = list(lines)

    def ask():
        if not queue:
            raise AssertionError("asked for more input than expected")
        line = queue.pop(0)
        if isinstance(line, BaseException):
            raise line
        return line

    monkeypatch.setattr(ui, "ask_prompt", ask)
    cli.converse(agent, make_agent=lambda p: agent, path="/w")
    return queue


def test_exit_without_a_conversation_leaves_straight_away(monkeypatch):
    monkeypatch.setattr(ui, "confirm_exit", lambda: pytest.fail("nothing to lose: don't ask"))
    run_converse(monkeypatch, Chatty([]), "/exit")


@pytest.mark.parametrize("answer, stays", [("y", False), ("yes", False), ("n", True), ("", True)])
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
    assert "Leave QA Harness?" in err and "Your conversation history will be lost." in err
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



# --- logging off ------------------------------------------------------------------------


def test_loading_screen_takes_any_message():
    rows = screen_lines(Screen(ui.loading_screen("Closing your tools", height=20, message="Logging off...")), 80, 20)
    [index] = [i for i, r in enumerate(rows) if "Logging off..." in r]
    assert index == (20 - 3) // 2 and "Loading QA Harness" not in "".join(rows)  # centred, like the start screen
    assert any("Closing your tools" in r for r in rows)


def test_logging_off_reads_its_wording_from_the_theme(terminal, monkeypatch, capsys, tmp_path):
    path = tmp_path / "t.yaml"
    path.write_text("text:\n  logging_off: 'See you soon...'\n", encoding="utf-8")
    ui.use_theme(themes.load(str(path), env={}))
    ui.screen.console = ui.make_console(force_terminal=True)
    slept = []
    monkeypatch.setattr(ui.components.loading.time, "sleep", lambda s: slept.append(s))
    with ui.logging_off() as step:
        step("Closing your tools")
    err = capsys.readouterr().err
    assert "See you soon..." in err and "\x1b[?1049h" in err
    assert 1.4 < slept[-1] <= ui.LOGGING_OFF_MIN_SECONDS  # its own, shorter minimum


def test_later_loading_screens_dont_count_from_terminal_open(terminal, monkeypatch, no_frame):
    slept = []
    monkeypatch.setattr(ui.components.loading.time, "sleep", lambda s: slept.append(s))
    monkeypatch.setenv(ui.LOADING_SINCE_ENV, str(_time.time() - 10))  # terminal opened long ago
    ui.adopt_terminal_frame()
    with ui.loading():
        pass
    with ui.logging_off():
        pass
    assert slept[0] == 0.0 and slept[1] > 1.0  # the exit screen still shows for its minimum


def test_normal_exit_shows_logging_off_while_closing_tools(monkeypatch):
    calls = []
    from contextlib import contextmanager

    @contextmanager
    def fake_logging_off(enabled=True):
        calls.append(("logging_off", enabled))
        yield lambda detail: calls.append(detail)

    class Box:
        def close(self):
            calls.append("close")

    monkeypatch.setattr(ui, "logging_off", fake_logging_off)
    monkeypatch.setattr(cli, "start_tools", lambda args: (Box(), None, None))
    monkeypatch.setattr(cli, "start_session", lambda *a, **k: None)
    monkeypatch.setattr(cli, "load_dotenv", lambda: None)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "dummy")
    cli.main(["dev"])
    assert calls == [("logging_off", True), "Closing your tools", "close"]


def test_errors_and_one_shot_runs_skip_logging_off(monkeypatch):
    seen = []
    from contextlib import contextmanager

    @contextmanager
    def fake_logging_off(enabled=True):
        seen.append(enabled)
        yield lambda detail: None

    monkeypatch.setattr(ui, "logging_off", fake_logging_off)
    monkeypatch.setattr(cli, "start_tools", lambda args: (None, None, None))
    monkeypatch.setattr(cli, "load_dotenv", lambda: None)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "dummy")
    monkeypatch.setattr(cli, "start_session", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    with pytest.raises(RuntimeError):
        cli.main(["dev"])
    monkeypatch.setattr(cli, "start_session", lambda *a, **k: None)
    cli.main(["dev", "-p", "hi"])
    assert seen == [False, False]



# --- settings check ------------------------------------------------------------------------

from harness import env_check  # noqa: E402

FULL_JIRA = {"JIRA_URL": "https://x.atlassian.net", "JIRA_USERNAME": "me", "JIRA_API_TOKEN": "t"}


def test_settings_ok_with_the_api_key():
    report = env_check.check({"ANTHROPIC_API_KEY": "sk-ant-real"})
    assert report.ok and report.missing_names == [] and report.incomplete == []


@pytest.mark.parametrize("value", [None, "", "   ", "sk-ant-..."])
def test_missing_or_example_api_key_blocks(value):
    env = {} if value is None else {"ANTHROPIC_API_KEY": value}
    report = env_check.check(env)
    assert not report.ok and report.missing_names == ["ANTHROPIC_API_KEY"]


def test_half_configured_integration_is_reported_but_doesnt_block():
    report = env_check.check({"ANTHROPIC_API_KEY": "k", "JIRA_URL": "https://x", "JIRA_USERNAME": "me"})
    assert report.ok
    assert report.incomplete == [("Jira", "api-token", ["JIRA_API_TOKEN"])]


def test_complete_or_absent_integrations_are_quiet():
    assert env_check.check({"ANTHROPIC_API_KEY": "k", **FULL_JIRA}).incomplete == []
    assert env_check.check({"ANTHROPIC_API_KEY": "k"}).incomplete == []


def test_jira_modes_come_from_the_jira_module():
    from harness.mcp.jira import AUTH_MODES

    assert env_check.INTEGRATIONS["Jira"] is AUTH_MODES


def test_every_variable_the_harness_reads_is_listed():
    """The constants cover every os.environ / getenv name used in harness/."""
    import re

    names = set()
    for path in (REPO / "harness").rglob("*.py"):
        names |= set(re.findall(r'environ(?:\.get)?\(?\[?"([A-Z_]+)"', path.read_text(encoding="utf-8")))
    known = set(env_check.REQUIRED) | set(env_check.OPTIONAL) | {
        key for modes in env_check.INTEGRATIONS.values() for keys in modes.values() for key in keys
    }
    system = {"TERM", "XDG_STATE_HOME", "XDG_CONFIG_HOME", "APPDATA", "NO_COLOR"}
    assert names - known - system == set()


def test_settings_box_lists_only_the_missing_names(tty, capsys):
    ui.show_env_problems(env_check.check({}))
    err = capsys.readouterr().err
    assert "Settings needed" in err and "These environment variables are missing:" in err
    assert "ANTHROPIC_API_KEY" in err
    assert "Add them to your .env file (see .env.example)" in err and "Ctrl+D" in err and "qa_harness" in err
    assert "console.anthropic.com" not in err  # names only, no explanations


def test_interactive_missing_settings_show_the_box_and_wait(monkeypatch):
    calls = []
    from contextlib import contextmanager

    @contextmanager
    def fake_loading(enabled=True, **kwargs):
        yield lambda detail: calls.append(detail)

    monkeypatch.setattr(ui, "loading", fake_loading)
    monkeypatch.setattr(ui, "is_plain", lambda: False)
    monkeypatch.setattr(ui.state, "is_plain", lambda: False)
    monkeypatch.setattr(ui, "show_env_problems", lambda report: calls.append(("box", report.missing_names)))
    monkeypatch.setattr(ui, "wait_for_exit_key", lambda: calls.append("waited"))
    monkeypatch.setattr(cli, "start_tools", lambda args: pytest.fail("don't start tools without the settings"))
    monkeypatch.setattr(cli, "load_dotenv", lambda: None)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(SystemExit) as exit_:
        cli.main(["dev"])
    assert exit_.value.code == cli.EXIT_ERROR
    assert calls[:3] == ["Checking your settings", ("box", ["ANTHROPIC_API_KEY"]), "waited"]


def test_incomplete_integration_shows_in_the_session_box(tty, monkeypatch, capsys):
    monkeypatch.setenv("JIRA_URL", "https://x")
    monkeypatch.setenv("JIRA_USERNAME", "me")
    monkeypatch.delenv("JIRA_API_TOKEN", raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    monkeypatch.setattr(cli, "load_dotenv", lambda: None)
    monkeypatch.setattr(ui, "is_plain", lambda: False)
    monkeypatch.setattr(ui.state, "is_plain", lambda: False)
    monkeypatch.setattr(cli, "start_tools", lambda args: (None, None, None))
    monkeypatch.setattr(cli, "start_session", lambda *a, **k: ui.show_info())
    for modes in env_check.INTEGRATIONS.values():  # only the half-filled Jira api-token mode
        for keys in modes.values():
            for key in keys:
                if key not in ("JIRA_URL", "JIRA_USERNAME"):
                    monkeypatch.delenv(key, raising=False)
    cli.main(["dev"])
    err = capsys.readouterr().err
    assert "Jira" in err and "not connected (missing JIRA_API_TOKEN)" in err



# --- tables in replies -------------------------------------------------------------------

TABLE_THEN_TEXT = """Intro.

| Role | Shorthand |
|---|---|
| Quality Assurance | qa |
| Software Engineering | dev |
Paragraph straight after the table.

Next paragraph."""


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



# --- spacing and the live preview -------------------------------------------------------------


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



# --- streaming without jumps ------------------------------------------------------------------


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



# --- line editing ---------------------------------------------------------------------------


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



# --- tip box ----------------------------------------------------------------------------------








# --- chat bubbles ------------------------------------------------------------------------------


@pytest.fixture
def wide_out(tty, monkeypatch):
    console = ui.make_console(force_terminal=True, stderr=False)
    console.size = (100, 40)
    monkeypatch.setattr(ui.screen, "out", console)
    return console


def plain_lines(text):
    return [re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", l).rstrip("\r") for l in text.splitlines()]


def test_agent_bubble_is_on_the_right_at_80_percent(wide_out, monkeypatch, capsys):
    monkeypatch.setattr(ui.Reply, "_show", lambda self, r: None)
    monkeypatch.setattr(ui.Reply, "_stop", lambda self: None)
    with ui.reply("Quality Assurance") as reply:
        reply.write("First paragraph.\n\nSecond paragraph.")
    lines = [l for l in plain_lines(capsys.readouterr().out) if l.strip()]
    assert lines[0].startswith(" " * 20 + "┌─ 🤖 Quality Assurance ─") and lines[0].endswith("┐")
    assert lines[-1].startswith(" " * 20 + "╰") and lines[-1].endswith("╯")
    from rich.cells import cell_len

    assert all(cell_len(l) == 100 for l in lines)  # 20 columns of indent + an 80-column bubble (🤖 is 2 wide)
    body = [l.strip() for l in lines[1:-1]]
    assert body == ["│ First paragraph." + " " * 61 + "│", "│" + " " * 78 + "│", "│ Second paragraph." + " " * 60 + "│"]


def test_live_view_lines_up_with_the_final_print(wide_out):
    """No jumping: the live view is the final print plus a temporary bottom edge."""
    reply = ui.Reply("Software Engineering")
    reply.styled = True
    console = ui.make_console(force_terminal=False, stderr=False)
    console.size = (100, 40)

    def render(renderable):
        return ["".join(s.text for s in line).rstrip() for line in console.render_lines(renderable, pad=False)]

    live = render(reply._live_view(reply._markdown("A paragraph being written")))
    printed = render(Group(Text(""), reply._open().top(), reply._frame.rows(reply._markdown("A paragraph being written"))))
    assert live[:-1] == printed and live[-1].strip().startswith("╰")


def test_approval_closes_the_bubble_and_the_reply_continues(wide_out, monkeypatch, capsys):
    monkeypatch.setattr(ui.Reply, "_show", lambda self, r: None)
    monkeypatch.setattr(ui.Reply, "_stop", lambda self: None)
    with ui.reply("Quality Assurance") as reply:
        reply.write("I'll update the ticket.")
        reply.pause()  # approval box goes here
        reply.thinking()
        reply.write("Done.")
    lines = [l.strip() for l in plain_lines(capsys.readouterr().out) if l.strip()]
    assert lines[0].startswith("┌─ 🤖 Quality Assurance ─")
    assert lines[2].startswith("╰")  # closed before the approval
    assert lines[3].startswith("┌─ 🤖 Quality Assurance (continued) ─")
    assert lines[-1].startswith("╰")


def test_no_title_keeps_the_old_layout(styled_out, monkeypatch, capsys):
    monkeypatch.setattr(ui.Reply, "_show", lambda self, r: None)
    monkeypatch.setattr(ui.Reply, "_stop", lambda self: None)
    with ui.reply() as reply:
        reply.write("Just text.")
    assert "┌" not in capsys.readouterr().out  # one-shot runs: no bubble






def test_converse_puts_messages_and_replies_in_bubbles(monkeypatch):
    calls = []

    class Agent:
        messages = []

        def run(self, prompt, on_text):
            on_text("reply")
            return "end_turn"

    lines = iter(["hello", "/exit"])
    monkeypatch.setattr(ui, "ask_prompt", lambda: next(lines))
    monkeypatch.setattr(ui, "show_user_message", lambda text: calls.append(("you", text)))
    real_reply = ui.reply
    monkeypatch.setattr(ui, "reply", lambda title=None: calls.append(("reply", title)) or real_reply(title))
    monkeypatch.setattr(ui, "confirm_exit", lambda: True)
    cli.converse(Agent(), make_agent=lambda p: None, path="/w", role="Quality Assurance")
    assert calls == [("you", "hello"), ("reply", "Quality Assurance")]



# --- input box --------------------------------------------------------------------------------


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



# --- input box (prompt_toolkit) -------------------------------------------------------------

from prompt_toolkit.input import create_pipe_input  # noqa: E402
from prompt_toolkit.output import DummyOutput  # noqa: E402


def run_box(keys, width=60):
    with create_pipe_input() as pipe:
        pipe.send_text(keys)
        return ui.input_app(width, input=pipe, output=DummyOutput()).run()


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
    assert typing.width == 56  # between "│ " and " │" of a 60-column box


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



def wrapped(text, width):
    """What the typing area shows: text with word_wrap_padding applied, cut into width-column lines."""
    padding = ui.word_wrap_padding(text, width, cwidth=lambda ch: 1)
    shown = "".join(" " * padding.get(i, 0) + ch for i, ch in enumerate(text))
    return [shown[i:i + width] for i in range(0, len(shown), width)]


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



# --- theme switcher ------------------------------------------------------------------------------


@pytest.mark.parametrize("raw, key", [("\x1b[C", "right"), ("\x1b[D", "left"), ("l", "right"), ("h", "left")])
def test_decode_left_right(raw, key):
    assert ui.decode_key(raw) == key


def test_picker_shows_the_theme_row(tty, no_raw_mode, capsys):
    ui.pick(OPTIONS, read=keys("enter"), theme_names=["sandstorm", "deep-blue"])
    err = capsys.readouterr().err
    assert "Theme" in err and "◀" in err and "sandstorm" in err and "▶" in err
    assert "←/→ theme" in err


def test_switching_previews_and_saves_the_theme(tty, no_raw_mode):
    assert ui.pick(OPTIONS, read=keys("right", "enter"), theme_names=["sandstorm", "deep-blue"]) == "qa"
    assert ui.current_theme().name == "deep-blue"  # in use straight away
    assert themes.selected_theme() == "deep-blue"  # and remembered for next time
    assert themes.load().name == "deep-blue"  # the next start (and the terminal hook) use it


def test_cancelling_goes_back_to_the_starting_theme(tty, no_raw_mode):
    assert ui.pick(OPTIONS, read=keys("right", "cancel"), theme_names=["sandstorm", "deep-blue"]) is None
    assert ui.current_theme().name == "sandstorm" and themes.selected_theme() is None


def test_switching_recolours_a_painted_window(terminal, no_raw_mode):
    ui.paint_terminal()
    terminal.getvalue()
    ui.pick(OPTIONS, read=keys("left", "enter"), theme_names=["sandstorm", "deep-blue"])
    assert "\x1b]11;#0a1f44\x07" in terminal.getvalue()  # deep-blue's window colour sent at once


def test_without_theme_names_there_is_no_theme_row(tty, no_raw_mode, capsys):
    ui.pick(OPTIONS, read=keys("right", "enter"))
    err = capsys.readouterr().err
    assert "◀" not in err and ui.current_theme().name == "sandstorm"


def test_theme_flag_hides_the_switcher(monkeypatch):
    seen = []
    monkeypatch.setattr(ui, "can_pick", lambda: True)
    monkeypatch.setattr(ui, "pick", lambda options, header_path=None, theme_names=None: seen.append(theme_names) or "qa")
    monkeypatch.setattr(cli, "_theme_flag", False)
    cli.choose_persona("/w")
    monkeypatch.setattr(cli, "_theme_flag", True)
    cli.choose_persona("/w")
    assert seen == [["sandstorm", "deep-blue"], None]


# --- shared rendering helpers (harness/ui/render.py) ------------------------------------------


def test_edges_for_a_box_shape():
    from rich.cells import cell_len

    shape = themes.default().box
    assert ui.render.edge_top(shape, 10) == "┌────────┐"
    assert ui.render.edge_divider(shape, 10) == "├────────┤"
    assert ui.render.edge_bottom(shape, 10) == "╰────────╯"
    labelled = ui.render.edge_top(shape, 20, " 🤖 Hi ")
    assert labelled.startswith("┌─ 🤖 Hi ─") and labelled.endswith("┐") and cell_len(labelled) == 20


def test_lines_of_renders_at_natural_height_and_given_width():
    console = Console(width=80, height=50, color_system=None)
    lines = ui.render.lines_of(console, Text("word " * 10), console.options.update(height=50), width=12)
    assert len(lines) == 5 and all(sum(len(s.text) for s in line) <= 12 for line in lines)


def test_live_screen_draws_straight_away(tty, capsys):
    with ui.render.live_screen(lambda: Text("drawn at once"), ui.screen.console, auto_refresh=False):
        pass
    assert "drawn at once" in capsys.readouterr().err


# --- one-line questions (harness/ui/ask.py) ------------------------------------------------------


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
