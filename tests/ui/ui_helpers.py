
"""Shared helpers for the UI tests (constants, renderers, key feeders)."""

import re
from pathlib import Path  # noqa: E402

from prompt_toolkit.input import create_pipe_input  # noqa: E402
from prompt_toolkit.output import DummyOutput  # noqa: E402
from rich.console import Console  # noqa: E402

from harness import __main__ as cli
from harness import theme as themes
from harness import (
    ui,
)

_DEFAULT = themes.default()


PAL = _DEFAULT.palette


TERM = _DEFAULT.terminal


def rgb(name):
    """A palette colour as the 'r;g;b' Rich writes in escape codes."""
    from rich.color import Color

    return ";".join(str(c) for c in Color.parse(PAL[name]).get_truecolor())


class Stdout:
    """What the harness wrote to stdout so far (pytest's capsys)."""

    def __init__(self, capsys):
        self._capsys, self._seen = capsys, ""

    def getvalue(self):
        self._seen += self._capsys.readouterr().out
        return self._seen


STOS_9 = ("jira__jira_update_issue", {"issue_key": "STOS-9", "fields": '{"issuetype": {"name": "Bug"}}'})


def answers(monkeypatch, *typed):
    """Type these answers, in order: through input() in plain mode and
    ask.read_line() (prompt_toolkit) in styled mode."""
    queue = list(typed)
    monkeypatch.setattr("builtins.input", lambda _prompt="": queue.pop(0))
    monkeypatch.setattr(ui.ask, "read_line", lambda _prompt, **kw: queue.pop(0))


def keys(*names):
    queue = list(names)
    return lambda: queue.pop(0)


OPTIONS = [("qa", "Quality Assurance"), ("dev", "Software Engineering")]


def screen_lines(renderable, width, height):
    """What the renderable looks like on a width x height screen, as text rows."""
    console = Console(width=width, height=height, theme=themes.default().rich(), color_system=None)
    rows = console.render_lines(renderable, console.options.update(height=height), pad=True)
    return ["".join(segment.text for segment in row) for row in rows]


REPO = Path(__file__).resolve().parents[2]  # the repository root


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


FULL_JIRA = {"JIRA_URL": "https://x.atlassian.net", "JIRA_USERNAME": "me", "JIRA_API_TOKEN": "t"}


TABLE_THEN_TEXT = """Intro.

| Role | Shorthand |
|---|---|
| Quality Assurance | qa |
| Software Engineering | dev |
Paragraph straight after the table.

Next paragraph."""


def plain_lines(text):
    return [re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", l).rstrip("\r") for l in text.splitlines()]


def run_box(keys, width=60):
    with create_pipe_input() as pipe:
        pipe.send_text(keys)
        return ui.input_app(width, input=pipe, output=DummyOutput()).run()


def wrapped(text, width):
    """What the typing area shows: text with word_wrap_padding applied, cut into width-column lines."""
    padding = ui.word_wrap_padding(text, width, cwidth=lambda ch: 1)
    shown = "".join(" " * padding.get(i, 0) + ch for i, ch in enumerate(text))
    return [shown[i:i + width] for i in range(0, len(shown), width)]
