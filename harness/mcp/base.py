"""MCP plumbing: server specs and a toolbox that exposes their tools to the agent.

The harness acts as an MCP *client*. Each integration (see jira.py, discord.py)
only describes how to launch its server; everything else lives here.
"""

import asyncio
import logging
import re
import threading
from contextlib import AsyncExitStack
from dataclasses import dataclass, field

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

log = logging.getLogger(__name__)

SEPARATOR = "__"  # exposed tool name = <server><SEPARATOR><tool>
_BAD_CHARS = re.compile(r"[^a-zA-Z0-9_-]")  # Claude API tool-name charset


@dataclass
class MCPServer:
    """How to launch one MCP server over stdio."""

    name: str
    command: str
    args: list[str] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)


class MCPToolbox:
    """Connects to MCP servers and presents their tools in Claude API format.

    The agent loop is synchronous and the MCP SDK is async, so the sessions
    live on one long-lived task in a background event loop. A task must enter
    and exit the stdio contexts itself, hence the `_main` / stop-event shape.
    """

    def __init__(self, servers):
        self._servers = list(servers)
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever, daemon=True)
        self._ready = threading.Event()
        self._stop = None  # asyncio.Event, created on the loop
        self._main_future = None
        self._sessions = {}  # exposed tool name -> (session, original tool name)
        self._definitions = []

    def start(self):
        self._thread.start()
        self._main_future = asyncio.run_coroutine_threadsafe(self._main(), self._loop)
        self._ready.wait()
        return self

    def definitions(self):
        return list(self._definitions)

    def call(self, name, arguments):
        """Run a tool. Returns (text, is_error); never raises for tool failures."""
        if name not in self._sessions:
            return f"Unknown tool: {name}", True
        session, tool = self._sessions[name]
        try:
            result = asyncio.run_coroutine_threadsafe(
                session.call_tool(tool, arguments), self._loop
            ).result()
        except Exception as exc:  # transport/protocol failure, not a tool error
            return f"{type(exc).__name__}: {exc}", True
        return _render(result.content), bool(result.is_error)

    def close(self):
        if self._stop is None:
            return
        self._loop.call_soon_threadsafe(self._stop.set)
        self._main_future.result(timeout=10)
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(timeout=5)

    async def _main(self):
        self._stop = asyncio.Event()
        try:
            async with AsyncExitStack() as stack:
                for server in self._servers:
                    try:
                        await self._connect(stack, server)
                    except Exception as exc:  # one bad server must not stop the rest
                        log.warning("MCP server %r unavailable: %s", server.name, exc)
                self._ready.set()
                await self._stop.wait()
        finally:
            self._ready.set()

    async def _connect(self, stack, server):
        params = StdioServerParameters(
            command=server.command, args=server.args, env=server.env or None
        )
        read, write = await stack.enter_async_context(stdio_client(params))
        session = await stack.enter_async_context(ClientSession(read, write))
        await session.initialize()
        for tool in (await session.list_tools()).tools:
            name = _BAD_CHARS.sub("_", f"{server.name}{SEPARATOR}{tool.name}")[:64]
            self._sessions[name] = (session, tool.name)
            self._definitions.append(
                {
                    "name": name,
                    "description": tool.description or "",
                    "input_schema": tool.input_schema,
                }
            )


def _render(content):
    parts = []
    for block in content:
        text = getattr(block, "text", None)
        parts.append(text if text is not None else f"[{block.type} content omitted]")
    return "\n".join(parts)
