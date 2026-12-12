"""The terminal hook: the shell-drawn first frame and harness.terminal."""

import subprocess  # noqa: E402
import time as _time  # noqa: E402

from rich.screen import Screen  # noqa: E402
from ui_helpers import REPO, screen_lines  # noqa: F401

from harness import terminal as terminal_cli  # noqa: E402
from harness import theme as themes
from harness import ui


def test_qa_harness_adopts_the_hook_frame_and_hides_the_variable(monkeypatch, no_frame):
    monkeypatch.setenv(ui.LOADING_SINCE_ENV, "1700000000.5")
    ui.adopt_terminal_frame()
    assert ui.screen.frame is True
    assert ui.screen.loading_since == 1700000000.5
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
    assert "Loading QA Harness..." in line1
    assert "\x1b[" in line1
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
    assert int(w1) > 0
    assert "Loading QA Harness..." in l1
    assert int(w2) == len("Connecting to your tools")
    assert "Connecting" in l2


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
    assert result.stdout == "done\n"
    assert result.stderr == ""
