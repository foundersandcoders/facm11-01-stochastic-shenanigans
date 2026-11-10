import asyncio
import sys
from pathlib import Path

import pytest

from qa_harness import refine
from qa_harness.cli import build_parser
from qa_harness.config import Config, ConfigError, McpServerConfig, parse
from qa_harness.session import Session
from qa_harness.llm import LLMResponse, Message, ProviderError, ToolCall, ToolResult, ToolSpec, Usage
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


# ---- session / slash commands ------------------------------------------------


def drive(tmp_path, llm, lines):
    """Run a Session against scripted input. Returns (session, said)."""
    feed = iter(lines)
    said: list[str] = []

    async def ask(_prompt):
        return next(feed, None)  # None == EOF

    async def go():
        async with Session(
            Config(output_dir=tmp_path), [], ask=ask, say=said.append, llm=llm, tools=EchoTools()
        ) as s:
            await s.run()
            return s

    return run(go()), said


def test_session_refine_feedback_done_saves_final_draft(tmp_path):
    llm = ScriptedLLM(say("draft 1"), say("draft 2"))
    s, _ = drive(tmp_path, llm, ["/refine T-1", "add a security test", "/done"])
    assert (tmp_path / "T-1.md").read_text().strip() == "draft 2"
    assert llm.seen[1][1][-1].text == "add a security test"
    assert "Refine this ticket: T-1" in llm.seen[0][1][0].text


def test_session_eof_behaves_like_done(tmp_path):
    drive(tmp_path, ScriptedLLM(say("draft")), ["/refine T-2"])
    assert (tmp_path / "T-2.md").read_text().strip() == "draft"


def test_session_save_to_custom_path_and_help(tmp_path):
    target = tmp_path / "sub" / "mine.md"
    s, said = drive(tmp_path, ScriptedLLM(say("d")), ["/help", "/refine T-3", f"/save {target}", "/quit"])
    assert target.read_text().strip() == "d"
    assert not (tmp_path / "T-3.md").exists()  # saved elsewhere, so /quit needed no confirmation
    help_text = next(m for m in said if m.startswith("Commands:"))
    for name in ("/refine", "/save", "/done", "/quit", "/help"):
        assert name in help_text


def test_session_guards_without_draft_and_unknown_command(tmp_path):
    llm = ScriptedLLM()  # any model call would raise IndexError
    s, said = drive(tmp_path, llm, ["hello?", "/save", "/nope", "/done"])
    assert any("No draft yet" in m for m in said)
    assert any("Nothing to save" in m for m in said)
    assert any("Unknown command /nope" in m for m in said)
    assert llm.seen == []


def test_session_quit_asks_before_discarding(tmp_path):
    s, _ = drive(tmp_path, ScriptedLLM(say("d")), ["/refine T-4", "/quit", "n", "/quit", "y"])
    assert not (tmp_path / "T-4.md").exists()
    assert s.running is False


def test_session_second_refine_asks_before_replacing(tmp_path):
    llm = ScriptedLLM(say("first"), say("second"))
    s, _ = drive(tmp_path, llm, ["/refine A-1", "/refine B-2", "n", "/refine B-2", "y", "/done"])
    assert s.ticket == "B-2" and (tmp_path / "B-2.md").read_text().strip() == "second"
    assert not (tmp_path / "A-1.md").exists()


def test_session_failed_first_pass_keeps_session_alive(tmp_path):
    class Down(ScriptedLLM):
        async def complete(self, **kw):
            raise ProviderError("api down")

    s, said = drive(tmp_path, Down(), ["/refine T-5", "/done"])
    assert any("api down" in m for m in said)
    assert s.draft == "" and s.ctx is None


def test_session_failed_revision_rolls_back(tmp_path):
    class Flaky(ScriptedLLM):
        async def complete(self, **kw):
            if len(self.seen) == 1:
                self.seen.append(("", []))
                raise RuntimeError("api down")
            return await super().complete(**kw)

    s, said = drive(tmp_path, Flaky(say("draft 1")), ["/refine T-6", "tweak", "/done"])
    assert (tmp_path / "T-6.md").read_text().strip() == "draft 1"
    assert any("Revision failed" in m for m in said)
    assert [m.role for m in s.ctx.messages] == ["user", "assistant"]


def test_cli_flags_work_before_or_after_subcommand():
    p = build_parser()
    a = p.parse_args(["refine", "X-1", "--server", "jira", "-v"])
    b = p.parse_args(["--server", "jira", "-v", "refine", "X-1"])
    assert (a.server, a.verbose, a.ticket) == (b.server, b.verbose, b.ticket) == ("jira", True, "X-1")
    assert p.parse_args([]).command is None  # bare `qa` -> session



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
