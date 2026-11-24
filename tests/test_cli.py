import pytest

import harness.__main__ as cli


class FakeAgent:
    def __init__(self):
        self.prompts = []

    def run(self, prompt, on_text):
        self.prompts.append(prompt)
        on_text(f"echo:{prompt}")


@pytest.fixture
def agent(monkeypatch):
    fake = FakeAgent()
    monkeypatch.setattr(cli, "Agent", lambda tools=None: fake)
    monkeypatch.setattr(cli, "build_toolbox", lambda: None)
    monkeypatch.setattr(cli, "load_dotenv", lambda: None)
    return fake


def feed(monkeypatch, *lines):
    """Make input() return these lines, then raise EOFError (Ctrl-D)."""
    it = iter(lines)

    def fake_input(_prompt=""):
        try:
            return next(it)
        except StopIteration:
            raise EOFError

    monkeypatch.setattr("builtins.input", fake_input)


def test_sends_prompts_to_agent_and_prints_reply(agent, monkeypatch, capsys):
    feed(monkeypatch, "hello", "/exit")

    cli.main()

    assert agent.prompts == ["hello"]
    assert "echo:hello" in capsys.readouterr().out


def test_exit_stops_before_later_prompts(agent, monkeypatch):
    feed(monkeypatch, "/exit", "never sent")

    cli.main()

    assert agent.prompts == []


def test_ctrl_d_quits(agent, monkeypatch):
    feed(monkeypatch, "one")

    cli.main()  # returns instead of raising EOFError

    assert agent.prompts == ["one"]


def test_blank_input_is_ignored_and_prompts_are_stripped(agent, monkeypatch):
    feed(monkeypatch, "", "   ", "  hi  ", "/exit")

    cli.main()

    assert agent.prompts == ["hi"]


def test_tells_the_user_when_no_mcp_integration_is_configured(agent, monkeypatch, capsys):
    feed(monkeypatch, "/exit")

    cli.main()

    assert "no integrations configured" in capsys.readouterr().err
