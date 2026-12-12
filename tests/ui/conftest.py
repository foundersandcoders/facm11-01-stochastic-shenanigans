"""Fixtures for the UI tests: a fresh UI state per test, fake terminals."""


import pytest
from ui_helpers import TERM, Stdout, keys  # noqa: F401

from harness import theme as themes
from harness import (
    ui,
)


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


@pytest.fixture
def terminal(monkeypatch, capsys):
    """Pretend stdout and stderr are both terminals. (Patching sys.stdout itself
    doesn't work: pytest's capture swaps it back between setup and the test.)"""
    monkeypatch.setattr(ui.term, "_isatty", lambda stream: True)
    monkeypatch.setattr(ui.screen, "console", ui.make_console(force_terminal=True))
    return Stdout(capsys)


@pytest.fixture
def no_raw_mode(monkeypatch):
    """pick() without touching the real terminal's mode."""
    from contextlib import contextmanager

    @contextmanager
    def fake():
        yield lambda: "cancel"

    monkeypatch.setattr(ui.keys, "_single_keys", fake)


@pytest.fixture
def styled_out(tty, monkeypatch):
    monkeypatch.setattr(ui.screen, "out", ui.make_console(force_terminal=True, stderr=False))


@pytest.fixture
def no_frame():
    yield
    ui.screen.frame, ui.screen.loading_since = False, None


@pytest.fixture
def wide_out(tty, monkeypatch):
    console = ui.make_console(force_terminal=True, stderr=False)
    console.size = (100, 40)
    monkeypatch.setattr(ui.screen, "out", console)
    return console
