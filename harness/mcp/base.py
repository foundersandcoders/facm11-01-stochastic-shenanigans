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
from datetime import datetime
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from harness import paths

log = logging.getLogger(__name__)

SEPARATOR = "__"  # exposed tool name = <server><SEPARATOR><tool>
_BAD_CHARS = re.compile(r"[^a-zA-Z0-9_-]")  # Claude API tool-name charset

# Used only when a server doesn't annotate its tools with readOnlyHint.
# A tool counts as read-only if its name has a read verb and no write verb;
# anything else is treated as a write, so unknown tools are gated.
_READ_VERBS = {"get", "search", "list", "read", "fetch", "find", "view", "describe"}
_WRITE_VERBS = {
    "create", "update", "delete", "remove", "add", "set", "edit", "transition",
    "post", "send", "link", "upload", "download", "assign", "move",
}


def default_log_dir():
    """Where MCP server stderr goes: $QA_HARNESS_LOG_DIR, else the XDG state dir."""
    return paths.log_dir()


def exposed_name(server_name, tool_name):
    """The name the model sees: <server>__<tool>, in the Claude API's charset."""
    return _BAD_CHARS.sub("_", f"{server_name}{SEPARATOR}{tool_name}")[:64]


def is_read_only(tool):
    """Classify an MCP tool: trust its readOnlyHint, else guess from its name."""
    hint = tool.annotations.read_only_hint if tool.annotations else None
    if hint is not None:
        return hint
    words = set(re.split(r"[^a-z]+", tool.name.lower()))
    return bool(words & _READ_VERBS) and not words & _WRITE_VERBS


@dataclass
class MCPServer:
    """How to launch one MCP server over stdio."""

    name: str
    command: str
    args: list[str] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)
    # Tools whose results may be cached: {tool name: days to keep}. Only read-only,
    # pure lookups (docs); never trackers or anything that must be fresh.
    cache: dict[str, int] = field(default_factory=dict)
    # Docs to look up for the service this server wraps (Context7 library ids or
    # names), used when the server is new (harness/adapters/dependencies.py).
    docs: list[str] = field(default_factory=list)


class MCPToolbox:
    """Connects to MCP servers and presents their tools in Claude API format.

    The agent loop is synchronous and the MCP SDK is async, so the sessions
    live on one long-lived task in a background event loop. A task must enter
    and exit the stdio contexts itself, hence the `_main` / stop-event shape.
    """

    def __init__(self, servers, log_dir=None):
        self._servers = list(servers)
        self.log_dir = Path(log_dir) if log_dir else default_log_dir()
        self._read_only = {}  # exposed tool name -> bool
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

    @property
    def servers(self):
        return list(self._servers)

    def definitions(self):
        return list(self._definitions)

    def is_read_only(self, name):
        return self._read_only.get(name, False)

    def log_path(self, server_name):
        return self.log_dir / f"mcp-{server_name}.log"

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
                        log.warning(
                            "MCP server %r unavailable: %s (server log: %s)",
                            server.name, exc, self.log_path(server.name),
                        )
                self._ready.set()
                await self._stop.wait()
        finally:
            self._ready.set()

    async def _connect(self, stack, server):
        params = StdioServerParameters(
            command=server.command, args=server.args, env=server.env or None
        )
        # The server's stderr (banners, tracebacks) goes to a log file, not the
        # user's terminal; the model already gets the error via the tool result.
        self.log_dir.mkdir(parents=True, exist_ok=True)
        errlog = stack.enter_context(open(self.log_path(server.name), "a", encoding="utf-8"))
        errlog.write(f"--- {datetime.now().isoformat(timespec='seconds')} start {server.command}\n")
        errlog.flush()
        read, write = await stack.enter_async_context(stdio_client(params, errlog=errlog))
        session = await stack.enter_async_context(ClientSession(read, write))
        await session.initialize()
        for tool in (await session.list_tools()).tools:
            name = exposed_name(server.name, tool.name)
            self._sessions[name] = (session, tool.name)
            self._read_only[name] = is_read_only(tool)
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
