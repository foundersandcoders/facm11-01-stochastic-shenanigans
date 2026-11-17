"""Minimal agentic loop: prompt in, model output out.

No tools yet. Each call to `Agent.run` appends the user prompt to the
conversation, streams Claude's reply, and appends the full assistant turn
back onto the history so the next prompt has the context.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from typing import Any, Callable

import anthropic

DEFAULT_MODEL = "claude-opus-5-5"
DEFAULT_SYSTEM = "You are a helpful assistant."

# Server-side refusal fallback: if the model's safety classifiers decline a
# request, the API re-runs it on a suitable fallback model in the same call.
FALLBACK_BETA = "server-side-fallback-2026-07-01"

# Block types that must be omitted when they appear before a `fallback` block
# (the declined model's internal state can't be replayed to the next model).
_PRE_FALLBACK_DROP = {"thinking", "redacted_thinking", "tool_use"}


def _echoable(content: list[Any]) -> list[Any]:
    """Return the assistant content in a form that can be sent back next turn."""
    last_fallback = max(
        (i for i, b in enumerate(content) if b.type == "fallback"), default=-1
    )
    return [
        b
        for i, b in enumerate(content)
        if i >= last_fallback or b.type not in _PRE_FALLBACK_DROP
    ]


@dataclass
class Agent:
    model: str = DEFAULT_MODEL
    system: str = DEFAULT_SYSTEM
    max_tokens: int = 64000
    effort: str = "medium"  # low | medium | high | xhigh | max
    client: anthropic.Anthropic = field(default_factory=anthropic.Anthropic)
    messages: list[dict[str, Any]] = field(default_factory=list)

    def run(self, prompt: str, on_text: Callable[[str], None] | None = None) -> str:
        """Send one user prompt and return the assistant's text reply.

        `on_text` is called with each text chunk as it streams in (e.g. to
        print live). The full assistant turn is kept in `self.messages`.
        """
        self.messages.append({"role": "user", "content": prompt})

        with self.client.beta.messages.stream(
            model=self.model,
            max_tokens=self.max_tokens,
            system=self.system,
            messages=self.messages,
            thinking={"type": "adaptive"},
            output_config={"effort": self.effort},
            betas=[FALLBACK_BETA],
            fallbacks="default",
        ) as stream:
            for text in stream.text_stream:
                if on_text:
                    on_text(text)
            response = stream.get_final_message()

        # Keep the whole content (thinking blocks included), not just the text.
        self.messages.append(
            {"role": "assistant", "content": _echoable(response.content)}
        )

        if response.stop_reason == "refusal":
            print("\n[declined: request was refused]", file=sys.stderr)
        elif response.stop_reason == "max_tokens":
            print("\n[truncated: hit max_tokens]", file=sys.stderr)

        return "".join(b.text for b in response.content if b.type == "text")

    def reset(self) -> None:
        self.messages.clear()
