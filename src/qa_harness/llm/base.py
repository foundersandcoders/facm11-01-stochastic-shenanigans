"""Provider-neutral types. The rest of the harness only ever sees these.

Swapping LLMs means writing one adapter that translates to/from these shapes
(see ``anthropic.py``). Nothing outside ``llm/`` imports a vendor SDK.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

class ProviderError(RuntimeError):
    """A provider failed in a way the user should see as a message, not a traceback."""


StopReason =Literal["end_turn", "tool_use", "max_tokens", "refusal", "other"]


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    input: dict[str, Any]


@dataclass(frozen=True)
class ToolResult:
    call_id: str
    content: str
    is_error: bool = False


@dataclass
class Message:
    """One conversation turn.

    ``raw`` / ``provider`` let an adapter stash its native representation of an
    assistant turn (e.g. thinking blocks with signatures) so it can replay it
    byte-for-byte on the next request. Other providers ignore it and rebuild
    from the neutral fields, so histories stay portable across providers.
    """

    role: Literal["user", "assistant"]
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    tool_results: list[ToolResult] = field(default_factory=list)
    raw: Any = None
    provider: str | None = None


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0

    def add(self, other: Usage) -> None:
        self.input_tokens += other.input_tokens
        self.output_tokens += other.output_tokens


@dataclass
class LLMResponse:
    message: Message
    stop_reason: StopReason
    usage: Usage = field(default_factory=Usage)


class LLMProvider(Protocol):
    name: str
    model: str

    async def complete(
        self,
        *,
        system: str,
        messages: list[Message],
        tools: list[ToolSpec],
    ) -> LLMResponse: ...
