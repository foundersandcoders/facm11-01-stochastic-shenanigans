"""The loading and logging-off screens."""

import time as _time  # noqa: E402

import pytest
from rich.screen import Screen  # noqa: E402
from ui_helpers import screen_lines  # noqa: F401

from harness import __main__ as cli
from harness import theme as themes
from harness import ui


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
