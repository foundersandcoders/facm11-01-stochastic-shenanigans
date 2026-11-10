import asyncio
import sys
from pathlib import Path

import pytest

from qa_harness import refine
from qa_harness.config import ConfigError, McpServerConfig, parse
from qa_harness.llm import LLMResponse, Message, ToolCall, ToolResult, ToolSpec, Usage
from qa_harness.llm.anthropic import AnthropicProvider
from qa_harness.loop import AgentLoop, Context, HarnessError
from qa_harness.mcp_tools import McpToolHost, namespaced

FAKE_SERVER = str(Path(__file__).with_name("fake_tracker.py"))


class ScriptedLLM:
    """Returns pre-baked responses and records what it was sent."""

    name = "scripted"
    model = "scripted-1"

    def __init__(self, *responses: LLMResponse) -> None:
        self.responses = list(responses)
        self.seen: list[tuple[str, list[Message]]] = []

    async def complete(self, *, system, messages, tools):
        self.seen.append((system, list(messages)))
        return self.responses.pop(0)


def say(text="", calls=(), stop="end_turn"):
    return LLMResponse(
        Message(role="assistant", text=text, tool_calls=list(calls)), stop, Usage(10, 5)
    )


class EchoTools:
    def specs(self):
        return [ToolSpec("echo", "echo", {"type": "object"})]

    async def call(self, name, arguments):
        if name == "boom":
            raise RuntimeError("kaput")
        return f"echo:{arguments}", False


def run(coro):
    return asyncio.run(coro)


# ---- loop -----------------------------------------------------------------


def test_loop_runs_tool_then_answers():
    llm = ScriptedLLM(say(calls=[ToolCall("1", "echo", {"a": 1})], stop="tool_use"), say("done"))
    ctx = Context(system="sys", messages=[Message(role="user", text="hi")])
    out = run(AgentLoop(llm, EchoTools()).run(ctx))
    assert out.text == "done"
    assert ctx.messages[2].tool_results == [ToolResult("1", "echo:{'a': 1}", False)]


def test_loop_reports_tool_exception_to_model():
    llm = ScriptedLLM(say(calls=[ToolCall("1", "boom", {})], stop="tool_use"), say("ok"))
    ctx = Context(system="s", messages=[Message(role="user", text="hi")])
    run(AgentLoop(llm, EchoTools()).run(ctx))
    result = ctx.messages[2].tool_results[0]
    assert result.is_error and "kaput" in result.content


def test_loop_step_limit():
    forever = [say(calls=[ToolCall(str(i), "echo", {})], stop="tool_use") for i in range(5)]
    ctx = Context(system="s", messages=[Message(role="user", text="hi")])
    with pytest.raises(HarnessError, match="No final answer"):
        run(AgentLoop(ScriptedLLM(*forever), EchoTools(), max_steps=3).run(ctx))


def test_loop_refusal_and_max_tokens():
    for stop in ("refusal", "max_tokens"):
        ctx = Context(system="s", messages=[Message(role="user", text="hi")])
        with pytest.raises(HarnessError):
            run(AgentLoop(ScriptedLLM(say("x", stop=stop)), EchoTools()).run(ctx))


def test_guides_extend_system_prompt_and_sensors_trigger_retry():
    class Guide:
        name = "g"

        def render(self, ctx):
            return "EXTRA"

    class NeedsFoo:
        name = "foo"

        async def check(self, ctx, answer):
            return [] if "foo" in answer.text else ["missing foo"]

    llm = ScriptedLLM(say("bar"), say("foo"))
    ctx = Context(system="base", messages=[Message(role="user", text="hi")], guides=[Guide()])
    out = run(AgentLoop(llm, EchoTools(), sensors=[NeedsFoo()]).run(ctx))
    assert out.text == "foo"
    assert llm.seen[0][0] == "base\n\nEXTRA"
    assert "missing foo" in llm.seen[1][1][-1].text


# ---- config ---------------------------------------------------------------


def test_config_env_expansion(monkeypatch):
    monkeypatch.setenv("TOK", "secret")
    cfg = parse({"mcp": {"x": {"url": "https://h/mcp", "headers": {"Authorization": "Bearer ${TOK}"}}}})
    assert cfg.servers["x"].headers["Authorization"] == "Bearer secret"


def test_config_missing_env_and_bad_transport():
    with pytest.raises(ConfigError, match="NOPE"):
        parse({"mcp": {"x": {"url": "${NOPE}"}}})
    with pytest.raises(ConfigError, match="exactly one"):
        parse({"mcp": {"x": {"command": "a", "url": "b"}}})


# ---- MCP (real stdio round trip) -------------------------------------------


def _fake(**kw):
    return McpServerConfig(name="fake", command=sys.executable, args=[FAKE_SERVER], **kw)


def test_mcp_exposes_only_read_only_by_default_and_calls_tool():
    async def go():
        async with McpToolHost([_fake()]) as host:
            names = [s.name for s in host.specs()]
            assert names == ["fake__get_issue"]
            assert host.hidden["fake"] == ["add_comment"]
            text, err = await host.call("fake__get_issue", {"key": "PROJ-1"})
            assert not err and "PROJ-1" in text and "expires" in text

    run(go())


def test_mcp_allow_and_deny():
    async def go():
        async with McpToolHost([_fake(allow=["add_comment"], deny=["get_issue"])]) as host:
            assert [s.name for s in host.specs()] == ["fake__add_comment"]

    run(go())


def test_namespacing_is_llm_safe():
    n = namespaced("jira", "search.issues/v2" + "x" * 80)
    assert len(n) <= 64 and "." not in n and "/" not in n


# ---- refine workflow --------------------------------------------------------


def test_refine_iterates_on_feedback_and_saves(tmp_path):
    llm = ScriptedLLM(say("draft 1"), say("draft 2"))
    lines = iter(["add a security test", "/done"])
    out: list[str] = []

    async def ask(_p):
        return next(lines)

    ctx = Context(system="s")
    path = tmp_path / "T-1.md"
    saved = run(refine.refine("T-1", AgentLoop(llm, EchoTools()), ctx, ask=ask, say=out.append, out_path=path))
    assert saved == path and path.read_text().strip() == "draft 2"
    assert llm.seen[1][1][-1].text == "add a security test"


def test_refine_failed_revision_rolls_back(tmp_path):
    class Flaky(ScriptedLLM):
        async def complete(self, **kw):
            if len(self.seen) == 1:
                self.seen.append(("", []))
                raise RuntimeError("api down")
            return await super().complete(**kw)

    llm = Flaky(say("draft 1"))
    lines = iter(["tweak", "/done"])

    async def ask(_p):
        return next(lines)

    ctx = Context(system="s")
    out: list[str] = []
    path = tmp_path / "x.md"
    run(refine.refine("T", AgentLoop(llm, EchoTools()), ctx, ask=ask, say=out.append, out_path=path))
    assert path.read_text().strip() == "draft 1"
    assert any("Revision failed" in o for o in out)
    assert [m.role for m in ctx.messages] == ["user", "assistant"]


def test_default_output_path_sanitises():
    assert refine.default_output_path(Path("o"), "https://x/y/PROJ-1").name == "https_x_y_PROJ-1.md"


# ---- anthropic adapter (no network) ----------------------------------------


def test_anthropic_message_conversion_and_raw_replay():
    p = AnthropicProvider(client=object())  # type: ignore[arg-type]
    user = Message(role="user", tool_results=[ToolResult("t1", "res", True)], text="more")
    assert p._to_api_message(user) == {
        "role": "user",
        "content": [
            {"type": "tool_result", "tool_use_id": "t1", "content": "res", "is_error": True},
            {"type": "text", "text": "more"},
        ],
    }
    native = [{"type": "thinking", "thinking": "", "signature": "sig"}]
    replay = Message(role="assistant", raw=native, provider="anthropic")
    assert p._to_api_message(replay)["content"] is native
    foreign = Message(role="assistant", text="hi", tool_calls=[ToolCall("c", "n", {"a": 1})], raw=native, provider="other")
    assert p._to_api_message(foreign)["content"][1] == {"type": "tool_use", "id": "c", "name": "n", "input": {"a": 1}}


def test_anthropic_complete_parses_sdk_message():
    from anthropic.types import Message as ApiMessage

    api = ApiMessage.model_validate(
        {
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "model": "claude-opus-5-5",
            "stop_reason": "tool_use",
            "stop_sequence": None,
            "usage": {"input_tokens": 7, "output_tokens": 3},
            "content": [
                {"type": "text", "text": "Looking."},
                {"type": "tool_use", "id": "tu_1", "name": "fake__get_issue", "input": {"key": "A-1"}},
            ],
        }
    )
    sent = {}

    class Messages:
        async def create(self, **kw):
            sent.update(kw)
            return api

    class Client:
        messages = Messages()

    p = AnthropicProvider(client=Client(), effort="high")  # type: ignore[arg-type]
    resp = run(
        p.complete(
            system="s",
            messages=[Message(role="user", text="hi")],
            tools=[ToolSpec("fake__get_issue", "d", {"type": "object"})],
        )
    )
    assert resp.stop_reason == "tool_use" and resp.usage.output_tokens == 3
    assert resp.message.tool_calls == [ToolCall("tu_1", "fake__get_issue", {"key": "A-1"})]
    assert sent["model"] == "claude-opus-5-5" and sent["output_config"] == {"effort": "high"}
    assert "thinking" not in sent and "temperature" not in sent
    # the raw blocks round-trip into the next request
    assert p._to_api_message(resp.message)["content"] == api.content
