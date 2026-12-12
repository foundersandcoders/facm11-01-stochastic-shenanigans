import pytest

from harness.approval import GatedTools, ask_in_terminal


class FakeTools:
    READ_ONLY = {"jira__jira_get_issue"}

    def __init__(self):
        self.calls = []

    def definitions(self):
        return [
            {"name": n, "description": "", "input_schema": {"type": "object"}}
            for n in ("jira__jira_get_issue", "jira__jira_add_comment", "discord__send")
        ]

    def is_read_only(self, name):
        return name in self.READ_ONLY

    def call(self, name, arguments):
        self.calls.append(name)
        return f"ran {name}", False


@pytest.fixture
def tools():
    return FakeTools()


def asker(answer):
    asked = []

    def ask(name, arguments):
        asked.append((name, arguments))
        return answer

    ask.asked = asked
    return ask


def test_read_only_tools_run_without_asking(tools):
    ask = asker(False)
    gated = GatedTools(tools, ask=ask)

    assert gated.call("jira__jira_get_issue", {}) == ("ran jira__jira_get_issue", False)
    assert ask.asked == []


def test_write_tools_ask_and_run_when_approved(tools):
    ask = asker(True)
    gated = GatedTools(tools, ask=ask)

    assert gated.call("jira__jira_add_comment", {"body": "hi"}) == (
        "ran jira__jira_add_comment",
        False,
    )
    assert ask.asked == [("jira__jira_add_comment", {"body": "hi"})]


def test_declined_write_is_an_error_result_and_does_not_run(tools):
    gated = GatedTools(tools, ask=asker(False))

    text, is_error = gated.call("jira__jira_add_comment", {})

    assert is_error
    assert "declined" in text
    assert tools.calls == []


def test_without_anyone_to_ask_writes_are_refused_with_a_hint(tools):
    gated = GatedTools(tools, ask=None)

    text, is_error = gated.call("jira__jira_add_comment", {})

    assert is_error
    assert "--allow 'jira__jira_add_comment'" in text
    assert tools.calls == []


def test_allow_patterns_skip_the_prompt(tools):
    ask = asker(False)
    gated = GatedTools(tools, ask=ask, allow=["jira__*"])

    gated.call("jira__jira_add_comment", {})

    assert tools.calls == ["jira__jira_add_comment"]
    assert ask.asked == []


def test_yolo_runs_everything(tools):
    gated = GatedTools(tools, ask=None, yolo=True)

    gated.call("discord__send", {})

    assert tools.calls == ["discord__send"]


def test_deny_hides_tools_and_refuses_calls_even_with_yolo(tools):
    gated = GatedTools(tools, deny=["discord__*"], yolo=True)

    assert [d["name"] for d in gated.definitions()] == [
        "jira__jira_get_issue",
        "jira__jira_add_comment",
    ]
    text, is_error = gated.call("discord__send", {})
    assert is_error
    assert "--deny" in text
    assert tools.calls == []


def test_provider_without_is_read_only_gates_everything():
    class Plain:
        def definitions(self):
            return []

        def call(self, name, arguments):
            return "ran", False

    text, is_error = GatedTools(Plain(), ask=None).call("anything", {})

    assert is_error
    assert text.startswith("Not run")


def test_history_records_every_requested_call(tools):
    gated = GatedTools(tools, ask=asker(False))

    gated.call("jira__jira_get_issue", {"key": "A-1"})
    gated.call("jira__jira_add_comment", {})

    assert gated.history == [
        {"name": "jira__jira_get_issue", "arguments": {"key": "A-1"}, "ran": True, "is_error": False},
        {"name": "jira__jira_add_comment", "arguments": {}, "ran": False, "is_error": True},
    ]


@pytest.mark.parametrize(("typed", "expected"), [("y", True), ("YES", True), ("", False), ("n", False)])
def test_terminal_prompt_needs_an_explicit_yes(monkeypatch, capsys, typed, expected):
    monkeypatch.setattr("builtins.input", lambda _p="": typed)

    assert ask_in_terminal("jira__x", {"key": "A-1"}) is expected
    assert '"key": "A-1"' in capsys.readouterr().err


def test_terminal_prompt_treats_ctrl_d_as_no(monkeypatch):
    def eof(_p=""):
        raise EOFError

    monkeypatch.setattr("builtins.input", eof)

    assert ask_in_terminal("jira__x", {}) is False


class PerCallTools(FakeTools):
    """A bash-like tool: read-only depends on the command; some are refused."""

    def definitions(self):
        return [{"name": "bash", "description": "", "input_schema": {"type": "object"}}]

    def is_read_only(self, name):
        return False

    def is_read_only_call(self, name, arguments):
        return arguments["command"] == "git status"

    def refusal(self, name, arguments):
        return "Refused: git push" if arguments["command"] == "git push" else None


def test_read_only_can_depend_on_the_arguments():
    tools, ask = PerCallTools(), asker(False)
    gate = GatedTools(tools, ask=ask)

    assert gate.call("bash", {"command": "git status"}) == ("ran bash", False)
    assert gate.call("bash", {"command": "ls"}) == ("The user declined to run bash.", True)
    assert ask.asked == [("bash", {"command": "ls"})]


@pytest.mark.parametrize("flags", [{}, {"yolo": True}, {"allow": ["bash"]}])
def test_refused_calls_are_never_asked_about_or_run(flags):
    tools, ask = PerCallTools(), asker(True)
    gate = GatedTools(tools, ask=ask, **flags)

    assert gate.call("bash", {"command": "git push"}) == ("Refused: git push", True)
    assert ask.asked == []
    assert tools.calls == []
    assert gate.history[-1]["ran"] is False
