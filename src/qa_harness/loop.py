"""The agentic loop, and the three things that surround it.

    context  - what the model sees (system prompt + message history)
    guides   - feedforward: steer the model *before* it acts (extra context)
    sensors  - feedback: inspect what the model produced *after* it acts

Only context and the loop are in use today. Guides and sensors are tiny
protocols with a hook point each, so adding one later is a new class, not a
rewrite. See docs/CONCEPTS.md.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from .llm import LLMProvider, Message, ToolResult, ToolSpec, Usage

MAX_TOOL_OUTPUT_CHARS = 20_000


class HarnessError(RuntimeError):
    pass


class ToolHost(Protocol):
    """Anything that can list tools and run them (an MCP server, local functions, ...)."""

    def specs(self) -> list[ToolSpec]: ...

    async def call(self, name: str, arguments: dict[str, Any]) -> tuple[str, bool]:
        """Run a tool. Returns (text, is_error)."""
        ...


class Guide(Protocol):
    """Feedforward control: contributes text to the system prompt."""

    name: str

    def render(self, ctx: Context) -> str | None: ...


class Sensor(Protocol):
    """Feedback control: examines a finished answer, returns problems to fix.

    Returning a non-empty list sends the problems back to the model as a user
    message and lets it try again (bounded by ``max_sensor_retries``).
    """

    name: str

    async def check(self, ctx: Context, answer: Message) -> list[str]: ...


@dataclass
class Context:
    """Everything the model is told. The single place to look when asking
    'what did the model actually see?'."""

    system: str
    messages: list[Message] = field(default_factory=list)
    guides: list[Guide] = field(default_factory=list)

    def render_system(self) -> str:
        parts = [self.system]
        for g in self.guides:
            extra = g.render(self)
            if extra:
                parts.append(extra)
        return "\n\n".join(parts)


@dataclass(frozen=True)
class Event:
    kind: str  # llm_call | llm_response | tool_call | tool_result | sensor
    data: dict[str, Any]


Observer = Callable[[Event], None]


class AgentLoop:
    def __init__(
        self,
        llm: LLMProvider,
        tools: ToolHost,
        *,
        max_steps: int = 20,
        sensors: list[Sensor] | None = None,
        max_sensor_retries: int = 2,
        observer: Observer | None = None,
    ) -> None:
        self.llm = llm
        self.tools = tools
        self.max_steps = max_steps
        self.sensors = sensors or []
        self.max_sensor_retries = max_sensor_retries
        self.observer = observer or (lambda _e: None)
        self.usage = Usage()

    async def run(self, ctx: Context) -> Message:
        """Advance the conversation until the model gives a final answer.

        The caller appends the new user message to ``ctx.messages`` first. On
        return, every message produced here has been appended to the context
        and the final assistant message is returned.
        """
        sensor_retries = 0
        for step in range(1, self.max_steps + 1):
            specs = self.tools.specs()
            self.observer(Event("llm_call", {"step": step, "messages": len(ctx.messages)}))
            resp = await self.llm.complete(
                system=ctx.render_system(), messages=ctx.messages, tools=specs
            )
            self.usage.add(resp.usage)
            ctx.messages.append(resp.message)
            self.observer(Event("llm_response", {"stop": resp.stop_reason, "usage": resp.usage}))

            if resp.stop_reason == "refusal":
                raise HarnessError("The model declined this request (stop_reason=refusal).")
            if resp.stop_reason == "max_tokens":
                raise HarnessError("The response hit max_tokens and was cut off; raise max_tokens in config.")

            if resp.message.tool_calls:
                results = [await self._run_tool(c.id, c.name, c.input) for c in resp.message.tool_calls]
                # All results for one assistant turn go back in a single user message.
                ctx.messages.append(Message(role="user", tool_results=results))
                continue

            problems = await self._sense(ctx, resp.message)
            if problems and sensor_retries < self.max_sensor_retries:
                sensor_retries += 1
                ctx.messages.append(
                    Message(role="user", text="Please fix these problems:\n- " + "\n- ".join(problems))
                )
                continue
            return resp.message

        raise HarnessError(f"No final answer after {self.max_steps} steps; stopping.")

    async def _run_tool(self, call_id: str, name: str, arguments: dict[str, Any]) -> ToolResult:
        self.observer(Event("tool_call", {"name": name, "input": arguments}))
        try:
            text, is_error = await self.tools.call(name, arguments)
        except Exception as e:  # a broken tool must not crash the loop; tell the model
            text, is_error = f"Tool {name!r} failed: {e}", True
        if len(text) > MAX_TOOL_OUTPUT_CHARS:
            text = text[:MAX_TOOL_OUTPUT_CHARS] + f"\n[truncated: {len(text)} chars total]"
        self.observer(Event("tool_result", {"name": name, "chars": len(text), "is_error": is_error}))
        return ToolResult(call_id=call_id, content=text, is_error=is_error)

    async def _sense(self, ctx: Context, answer: Message) -> list[str]:
        problems: list[str] = []
        for s in self.sensors:
            found = await s.check(ctx, answer)
            if found:
                self.observer(Event("sensor", {"name": s.name, "problems": found}))
                problems += found
        return problems
