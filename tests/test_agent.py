from types import SimpleNamespace

import pytest

import harness.agent
from harness.agent import MODEL, Agent


class FakeStream:
    def __init__(self, chunks, stop_reason):
        self.text_stream = iter(chunks)
        self._final = SimpleNamespace(
            content=[SimpleNamespace(type="text", text="".join(chunks))],
            stop_reason=stop_reason,
        )

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def get_final_message(self):
        return self._final


class FakeClient:
    """Stands in for anthropic.Anthropic(); returns queued replies in order."""

    def __init__(self):
        self.replies = []
        self.calls = []
        self.messages = SimpleNamespace(stream=self._stream)

    def reply(self, *chunks, stop_reason="end_turn"):
        self.replies.append(FakeStream(list(chunks), stop_reason))

    def _stream(self, **kwargs):
        # Snapshot: the agent mutates its history after the call.
        self.calls.append({**kwargs, "messages": list(kwargs["messages"])})
        return self.replies.pop(0)


@pytest.fixture
def client(monkeypatch):
    fake = FakeClient()
    monkeypatch.setattr(harness.agent.anthropic, "Anthropic", lambda: fake)
    return fake


def test_streams_text_chunks_to_callback(client):
    client.reply("Hel", "lo")
    chunks = []

    Agent().run("hi", on_text=chunks.append)

    assert chunks == ["Hel", "lo"]


def test_records_user_and_assistant_turns(client):
    client.reply("Hello")
    agent = Agent()

    agent.run("hi", on_text=lambda t: None)

    assert [m["role"] for m in agent.messages] == ["user", "assistant"]
    assert agent.messages[0]["content"] == "hi"
    assert agent.messages[1]["content"][0].text == "Hello"


def test_sends_prior_history_on_next_turn(client):
    client.reply("OK")
    client.reply("42")
    agent = Agent()

    agent.run("My favourite number is 7.", on_text=lambda t: None)
    agent.run("Times 6?", on_text=lambda t: None)

    sent = client.calls[1]["messages"]
    assert [m["role"] for m in sent] == ["user", "assistant", "user"]
    assert sent[0]["content"] == "My favourite number is 7."
    assert sent[2]["content"] == "Times 6?"


def test_uses_configured_model_and_max_tokens(client):
    client.reply("ok")

    Agent().run("hi", on_text=lambda t: None)

    assert client.calls[0]["model"] == MODEL
    assert client.calls[0]["max_tokens"] == 64000


def test_returns_the_stop_reason_without_printing(client, capsys):
    client.reply("partial", stop_reason="max_tokens")
    client.reply("done")
    agent = Agent()

    assert agent.run("hi", on_text=lambda t: None) == "max_tokens"
    assert agent.run("again", on_text=lambda t: None) == "end_turn"
    assert capsys.readouterr().out == ""


def test_returns_max_steps_when_the_tool_loop_never_ends(client, monkeypatch):
    monkeypatch.setattr(harness.agent, "MAX_STEPS", 2)
    for i in range(2):
        use = SimpleNamespace(type="tool_use", id=f"u{i}", name="t", input={})
        client.replies.append(FakeStream([], "tool_use"))
        client.replies[-1]._final.content = [use]

    assert Agent(tools=FakeTools()).run("go", on_text=lambda t: None) == "max_steps"


class FakeTools:
    def __init__(self):
        self.calls = []

    def definitions(self):
        return [{"name": "t", "description": "", "input_schema": {"type": "object"}}]

    def call(self, name, arguments):
        self.calls.append((name, arguments))
        return "tool says hi", False


def test_runs_tool_calls_then_continues_until_end_turn(client):
    use = SimpleNamespace(type="tool_use", id="u1", name="t", input={"a": 1})
    client.replies.append(FakeStream([], "tool_use"))
    client.replies[0]._final.content = [use]
    client.reply("all done")
    tools, chunks = FakeTools(), []
    agent = Agent(tools=tools)

    agent.run("go", on_text=chunks.append)

    assert tools.calls == [("t", {"a": 1})]
    assert chunks == ["all done"]
    assert client.calls[0]["tools"] == tools.definitions()
    result = client.calls[1]["messages"][-1]["content"][0]
    assert result == {
        "type": "tool_result",
        "tool_use_id": "u1",
        "content": "tool says hi",
        "is_error": False,
    }


def test_omits_tools_param_without_a_provider(client):
    client.reply("ok")

    Agent().run("hi", on_text=lambda t: None)

    assert "tools" not in client.calls[0]


def test_failed_turn_leaves_history_unchanged(client):
    client.reply("fine")
    agent = Agent()
    agent.run("one", on_text=lambda t: None)
    before = list(agent.messages)

    def boom(t):
        raise RuntimeError("stream died")

    client.reply("x")
    with pytest.raises(RuntimeError):
        agent.run("two", on_text=boom)

    assert agent.messages == before


SYSTEM = [{"type": "text", "text": "skills", "cache_control": {"type": "ephemeral"}}]


def test_omits_system_param_without_a_system_prompt(client):
    client.reply("ok")

    Agent().run("hi", on_text=lambda t: None)

    assert "system" not in client.calls[0]


def test_sends_the_system_prompt_when_given(client):
    client.reply("ok")

    Agent(system=SYSTEM).run("hi", on_text=lambda t: None)

    assert client.calls[0]["system"] == SYSTEM


def test_set_system_changes_only_later_requests_and_keeps_history(client):
    client.reply("one")
    client.reply("two")
    agent = Agent()
    agent.run("first", on_text=lambda t: None)

    agent.set_system(SYSTEM)
    agent.run("second", on_text=lambda t: None)

    assert "system" not in client.calls[0]
    assert client.calls[1]["system"] == SYSTEM
    user_turns = [m["content"] for m in client.calls[1]["messages"] if m["role"] == "user"]
    assert user_turns == ["first", "second"]


def test_set_system_none_removes_the_system_prompt(client):
    client.reply("ok")
    agent = Agent(system=SYSTEM)

    agent.set_system(None)
    agent.run("hi", on_text=lambda t: None)

    assert "system" not in client.calls[0]


def test_every_request_uses_automatic_caching(client):
    use = SimpleNamespace(type="tool_use", id="u1", name="t", input={})
    client.replies.append(FakeStream([], "tool_use"))
    client.replies[0]._final.content = [use]
    client.reply("done")

    Agent(tools=FakeTools()).run("go", on_text=lambda t: None)

    assert len(client.calls) == 2
    assert all(c["cache_control"] == {"type": "ephemeral"} for c in client.calls)
