"""LLM providers. Add a new one by writing an adapter and registering it here."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .base import LLMProvider, LLMResponse, Message, ProviderError, ToolCall, ToolResult, ToolSpec, Usage

__all__ = [
    "LLMProvider",
    "LLMResponse",
    "Message",
    "ProviderError",
    "ToolCall",
    "ToolResult",
    "ToolSpec",
    "Usage",
    "create_provider",
]


def _anthropic(**opts: Any) -> LLMProvider:
    from .anthropic import AnthropicProvider  # lazy: only import the SDK you use

    return AnthropicProvider(**opts)


# name -> factory(**options). Options are the [llm] keys minus `provider`.
PROVIDERS: dict[str, Callable[..., LLMProvider]] = {"anthropic": _anthropic}


def create_provider(name: str, **opts: Any) -> LLMProvider:
    try:
        factory = PROVIDERS[name]
    except KeyError:
        raise ValueError(f"Unknown LLM provider {name!r}. Available: {', '.join(PROVIDERS)}") from None
    return factory(**{k: v for k, v in opts.items() if v is not None})
