"""Claude adapter. Translates neutral types <-> the Anthropic Messages API."""

from __future__ import annotations

from typing import Any

import anthropic

from .base import LLMResponse, Message, ProviderError, StopReason, ToolCall, ToolSpec, Usage

DEFAULT_MODEL = "claude-opus-5-5"
DEFAULT_MAX_TOKENS = 16000

_STOP_REASONS: dict[str, StopReason] = {
    "end_turn": "end_turn",
    "stop_sequence": "end_turn",
    "tool_use": "tool_use",
    "max_tokens": "max_tokens",
    "refusal": "refusal",
}


class AnthropicProvider:
    name = "anthropic"

    def __init__(
        self,
        model: str = DEFAULT_MODEL,
        *,
        max_tokens: int = DEFAULT_MAX_TOKENS,
        effort: str | None = None,
        client: anthropic.AsyncAnthropic | None = None,
    ) -> None:
        self.model = model
        self.max_tokens = max_tokens
        self.effort = effort
        # Credentials come from the environment (ANTHROPIC_API_KEY or `ant auth login`).
        self._client = client or anthropic.AsyncAnthropic()

    async def complete(
        self,
        *,
        system: str,
        messages: list[Message],
        tools: list[ToolSpec],
    ) -> LLMResponse:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "system": system,
            "messages": [self._to_api_message(m) for m in messages],
        }
        if tools:
            kwargs["tools"] = [
                {"name": t.name, "description": t.description, "input_schema": t.input_schema}
                for t in tools
            ]
        if self.effort:
            kwargs["output_config"] = {"effort": self.effort}
        # Thinking is left at the model default (adaptive on current Claude models).

        try:
            response = await self._client.messages.create(**kwargs)
        except anthropic.APIError as e:
            raise ProviderError(f"Anthropic API error: {e}") from e
        except TypeError as e:
            # The SDK only validates credentials when sending the first request.
            if "authentication method" in str(e):
                raise ProviderError(
                    "No Anthropic credentials found. Set ANTHROPIC_API_KEY or run `ant auth login`."
                ) from e
            raise

        text = "".join(b.text for b in response.content if b.type == "text")
        calls = [
            ToolCall(id=b.id, name=b.name, input=dict(b.input))
            for b in response.content
            if b.type == "tool_use"
        ]
        message = Message(
            role="assistant",
            text=text,
            tool_calls=calls,
            raw=list(response.content),  # incl. thinking blocks; replayed unchanged
            provider=self.name,
        )
        return LLMResponse(
            message=message,
            stop_reason=_STOP_REASONS.get(response.stop_reason or "", "other"),
            usage=Usage(response.usage.input_tokens, response.usage.output_tokens),
        )

    def _to_api_message(self, m: Message) -> dict[str, Any]:
        if m.role == "assistant":
            if m.provider == self.name and m.raw is not None:
                return {"role": "assistant", "content": m.raw}
            content: list[dict[str, Any]] = []
            if m.text:
                content.append({"type": "text", "text": m.text})
            content += [
                {"type": "tool_use", "id": c.id, "name": c.name, "input": c.input}
                for c in m.tool_calls
            ]
            return {"role": "assistant", "content": content}

        # User turn: tool_result blocks must come first, then any free text.
        content = [
            {
                "type": "tool_result",
                "tool_use_id": r.call_id,
                "content": r.content,
                **({"is_error": True} if r.is_error else {}),
            }
            for r in m.tool_results
        ]
        if m.text:
            content.append({"type": "text", "text": m.text})
        return {"role": "user", "content": content}
