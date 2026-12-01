import pytest

import harness.__main__ as cli


class FakeAgent:
    def __init__(self):
        self.prompts = []

    def run(self, prompt, on_text):
        self.prompts.append(prompt)
        on_text(f"echo:{prompt}")
        return "end_turn"


@pytest.fixture
def agent(monkeypatch):
    fake = FakeAgent()
    monkeypatch.setattr(cli, "Agent", lambda tools=None, system=None: fake)
    monkeypatch.setattr(cli, "build_toolbox", lambda: None)
    monkeypatch.setattr(cli, "load_dotenv", lambda: None)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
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

    cli.main(["qa"])

    assert agent.prompts == ["hello"]
    assert "echo:hello" in capsys.readouterr().out


def test_exit_stops_before_later_prompts(agent, monkeypatch):
    feed(monkeypatch, "/exit", "never sent")

    cli.main(["qa"])

    assert agent.prompts == []


def test_ctrl_d_quits(agent, monkeypatch):
    feed(monkeypatch, "one")

    cli.main(["qa"])  # returns instead of raising EOFError

    assert agent.prompts == ["one"]


def test_blank_input_is_ignored_and_prompts_are_stripped(agent, monkeypatch):
    feed(monkeypatch, "", "   ", "  hi  ", "/exit")

    cli.main(["qa"])

    assert agent.prompts == ["hi"]


def test_tells_the_user_when_no_mcp_integration_is_configured(agent, monkeypatch, capsys):
    feed(monkeypatch, "/exit")

    cli.main(["qa"])

    assert "no integrations configured" in capsys.readouterr().err


def test_missing_api_key_exits_with_a_clear_message(agent, monkeypatch, capsys):
    monkeypatch.delenv("ANTHROPIC_API_KEY")

    with pytest.raises(SystemExit) as exc:
        cli.main(["qa"])

    assert exc.value.code == 1
    assert "ANTHROPIC_API_KEY is not set" in capsys.readouterr().err


def test_api_error_is_reported_and_the_session_continues(agent, monkeypatch, capsys):
    import anthropic

    calls = []

    def run(prompt, on_text):
        calls.append(prompt)
        if prompt == "bad":
            raise anthropic.APIError("connection lost", request=None, body=None)

    agent.run = run
    feed(monkeypatch, "bad", "good", "/exit")

    cli.main(["qa"])

    assert calls == ["bad", "good"]
    assert "[error] APIError: connection lost" in capsys.readouterr().err


# --- one-shot mode (-p) -------------------------------------------------------

import json


def test_prompt_flag_runs_once_and_exits_zero(agent, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["qa", "-p", "  summarise A-1 "])

    assert exc.value.code == 0
    assert agent.prompts == ["summarise A-1"]
    assert "echo:summarise A-1" in capsys.readouterr().out


def test_prompt_dash_reads_stdin(agent, monkeypatch):
    import io

    monkeypatch.setattr("sys.stdin", io.StringIO("from a pipe\n"))

    with pytest.raises(SystemExit):
        cli.main(["qa", "-p", "-"])

    assert agent.prompts == ["from a pipe"]


def test_empty_prompt_is_an_error(agent, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["qa", "-p", "  "])

    assert exc.value.code == 1
    assert agent.prompts == []


def test_json_output_is_a_single_object_on_stdout(agent, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["qa", "-p", "hi", "--json"])

    assert exc.value.code == 0
    assert json.loads(capsys.readouterr().out) == {
        "result": "echo:hi",
        "stop_reason": "end_turn",
        "tool_calls": [],
    }


def test_json_without_prompt_is_a_usage_error(agent):
    with pytest.raises(SystemExit) as exc:
        cli.main(["qa", "--json"])

    assert exc.value.code == 2


def test_incomplete_run_exits_three(agent, capsys):
    agent.run = lambda prompt, on_text: "max_steps"

    with pytest.raises(SystemExit) as exc:
        cli.main(["qa", "-p", "hi"])

    assert exc.value.code == 3
    assert "[stopped: max_steps]" in capsys.readouterr().err


def test_api_error_in_one_shot_exits_one(agent, capsys):
    import anthropic

    def run(prompt, on_text):
        raise anthropic.APIError("connection lost", request=None, body=None)

    agent.run = run

    with pytest.raises(SystemExit) as exc:
        cli.main(["qa", "-p", "hi"])

    assert exc.value.code == 1
    assert "connection lost" in capsys.readouterr().err


# --- approval wiring ----------------------------------------------------------


class FakeToolbox:
    log_dir = "/tmp/logs"
    closed = False

    def definitions(self):
        return [{"name": n, "description": "", "input_schema": {}} for n in ("jira__get", "jira__create")]

    def is_read_only(self, name):
        return name == "jira__get"

    def call(self, name, arguments):
        return "ok", False

    def close(self):
        self.closed = True


@pytest.fixture
def toolbox(agent, monkeypatch):
    box = FakeToolbox()
    seen = {}
    monkeypatch.setattr(cli, "build_toolbox", lambda: box)
    monkeypatch.setattr(cli, "Agent", lambda tools=None, system=None: seen.setdefault("tools", tools) and agent)
    box.seen = seen
    return box


def test_interactive_mode_asks_before_writes(toolbox, monkeypatch):
    feed(monkeypatch, "/exit")

    cli.main(["qa"])

    tools = toolbox.seen["tools"]
    assert tools._ask is cli.ask_in_terminal
    assert toolbox.closed


def test_one_shot_mode_never_asks_and_respects_flags(toolbox):
    with pytest.raises(SystemExit):
        cli.main(["qa", "-p", "hi", "--allow", "jira__*", "--deny", "jira__create"])

    tools = toolbox.seen["tools"]
    assert tools._ask is None
    assert [d["name"] for d in tools.definitions()] == ["jira__get"]
    assert toolbox.closed


def test_json_lists_the_tool_calls(toolbox, agent, capsys):
    def run(prompt, on_text):
        toolbox.seen["tools"].call("jira__create", {"summary": "x"})
        on_text("refused")
        return "end_turn"

    agent.run = run

    with pytest.raises(SystemExit):
        cli.main(["qa", "-p", "make one", "--json"])

    assert json.loads(capsys.readouterr().out)["tool_calls"] == [
        {"name": "jira__create", "arguments": {"summary": "x"}, "ran": False, "is_error": True}
    ]


# --- personas -----------------------------------------------------------------


@pytest.fixture
def systems(agent, monkeypatch):
    """The system prompt of every Agent the CLI creates."""
    seen = []
    monkeypatch.setattr(cli, "Agent", lambda tools=None, system=None: seen.append(system) or agent)
    return seen


prompt_for = cli.system_prompt


@pytest.mark.parametrize("persona", list(cli.PERSONAS))
def test_persona_prompt_then_shared_rules_become_the_system_prompt(persona, systems, monkeypatch):
    feed(monkeypatch, "/exit")

    cli.main([persona])

    own = (cli.PERSONAS_DIR / persona / "system_prompt.md").read_text(encoding="utf-8")
    shared = (cli.PERSONAS_DIR / "shared.md").read_text(encoding="utf-8")
    assert systems == [prompt_for(persona)]
    assert systems[0].startswith(f"# You are the {cli.PERSONAS[persona]}")
    assert systems[0] == f"{own.rstrip()}\n\n{shared}"
    assert "## Missing tools" in systems[0]


def test_use_switches_to_a_fresh_agent(systems, monkeypatch, capsys):
    feed(monkeypatch, "/use dev", "/use ops", "/exit")

    cli.main(["qa"])

    assert systems == [prompt_for("qa"), prompt_for("dev")]
    assert "usage: /use qa|dev" in capsys.readouterr().err


@pytest.mark.parametrize("answer", ["2", "dev"])
def test_without_a_persona_a_menu_asks_by_number_or_name(answer, systems, agent, monkeypatch, capsys):
    feed(monkeypatch, "nope", answer, "hi", "/exit")

    cli.main([])

    assert systems == [prompt_for("dev")]
    assert agent.prompts == ["hi"]
    assert "2. dev  Developer Agent" in capsys.readouterr().err


def test_ctrl_d_at_the_menu_quits(systems, monkeypatch):
    feed(monkeypatch)

    cli.main([])

    assert systems == []


def test_one_shot_needs_a_persona(agent):
    with pytest.raises(SystemExit) as exc:
        cli.main(["-p", "hi"])

    assert exc.value.code == 2
    assert agent.prompts == []


def test_startup_does_not_list_the_tools(toolbox, monkeypatch, capsys):
    feed(monkeypatch, "/exit")

    cli.main(["qa"])

    err = capsys.readouterr().err
    assert "jira__get" not in err
    assert "[mcp] tools" not in err
