"""Connect to MCP servers (Jira, Linear, ...) and expose their tools to the loop.

Safety default: only tools the server marks ``readOnlyHint=true`` are exposed.
Refinement only needs to *read* tickets. Widen per server with ``expose = "all"``
or ``allow = [...]`` in the config, and hide with ``deny = [...]``.
"""

from __future__ import annotations

import re
from contextlib import AsyncExitStack
from dataclasses import dataclass
from typing import Any

from mcp import Client
from mcp.client.stdio import StdioServerParameters
from mcp_types import Tool

from .config import McpServerConfig
from .llm import ToolSpec

_BAD_CHARS = re.compile(r"[^A-Za-z0-9_-]")


@dataclass
class _Route:
    client: Client
    server: str
    tool: str


def is_exposed(tool: Tool, cfg: McpServerConfig) -> bool:
    if tool.name in cfg.deny:
        return False
    if tool.name in cfg.allow or cfg.expose == "all":
        return True
    return bool(tool.annotations and tool.annotations.read_only_hint)


def namespaced(server: str, tool: str) -> str:
    """LLM tool names are restricted to [A-Za-z0-9_-]{1,64}; prefix avoids cross-server clashes."""
    return _BAD_CHARS.sub("_", f"{server}__{tool}")[:64]


def _render(result: Any) -> str:
    parts = []
    for block in result.content:
        text = getattr(block, "text", None)
        parts.append(text if text is not None else f"[non-text content: {block.type}]")
    return "\n".join(parts)


class McpToolHost:
    """Async context manager that owns the MCP connections for a session."""

    def __init__(self, servers: list[McpServerConfig]) -> None:
        self._configs = servers
        self._stack = AsyncExitStack()
        self._routes: dict[str, _Route] = {}
        self._specs: list[ToolSpec] = []
        self.hidden: dict[str, list[str]] = {}  # server -> tools not exposed (for `qa-harness tools`)

    async def __aenter__(self) -> McpToolHost:
        try:
            for cfg in self._configs:
                await self._connect(cfg)
        except BaseException:
            await self._stack.aclose()
            raise
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self._stack.aclose()

    async def _connect(self, cfg: McpServerConfig) -> None:
        if cfg.command:
            target: Any = StdioServerParameters(command=cfg.command, args=cfg.args, env=cfg.env or None)
        elif cfg.headers:
            import httpx2
            from mcp.client.streamable_http import streamable_http_client

            http = await self._stack.enter_async_context(
                httpx2.AsyncClient(headers=cfg.headers, timeout=httpx2.Timeout(30, read=300))
            )
            target = streamable_http_client(cfg.url, http_client=http)
        else:
            target = cfg.url

        client = await self._stack.enter_async_context(Client(target))

        tools: list[Tool] = []
        cursor: str | None = None
        while True:
            page = await client.list_tools(cursor=cursor)
            tools += page.tools
            cursor = page.next_cursor
            if not cursor:
                break

        self.hidden[cfg.name] = []
        for t in tools:
            if not is_exposed(t, cfg):
                self.hidden[cfg.name].append(t.name)
                continue
            name = namespaced(cfg.name, t.name)
            self._routes[name] = _Route(client, cfg.name, t.name)
            self._specs.append(
                ToolSpec(
                    name=name,
                    description=t.description or t.title or t.name,
                    input_schema=t.input_schema or {"type": "object", "properties": {}},
                )
            )

    def specs(self) -> list[ToolSpec]:
        return list(self._specs)

    async def call(self, name: str, arguments: dict[str, Any]) -> tuple[str, bool]:
        route = self._routes.get(name)
        if route is None:
            return f"Unknown tool {name!r}", True
        result = await route.client.call_tool(route.tool, arguments)
        return _render(result), bool(result.is_error)
