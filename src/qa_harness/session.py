"""An interactive session: owns the connections, the current draft, and the REPL.

The model is only connected (and MCP servers only started) on the first /refine,
so `qa` starts instantly and /help works without credentials.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from contextlib import AsyncExitStack
from pathlib import Path
from typing import Any

from . import refine
from .commands import REGISTRY
from .config import Config, ConfigError, McpServerConfig
from .llm import LLMProvider, Message, create_provider
from .loop import AgentLoop, Context, Observer, ToolHost
from .mcp_tools import McpToolHost

Ask = Callable[[str], Awaitable[str | None]]  # returns None on EOF (Ctrl-D)
Say = Callable[[str], None]

PROMPT = "qa> "


class Session:
    def __init__(
        self,
        cfg: Config,
        servers: list[McpServerConfig],
        *,
        ask: Ask,
        say: Say,
        provider: str | None = None,
        provider_options: dict[str, Any] | None = None,
        observer: Observer | None = None,
        # Test seams: bypass real model / MCP connections.
        llm: LLMProvider | None = None,
        tools: ToolHost | None = None,
    ) -> None:
        self.cfg = cfg
        self.servers = servers
        self.ask = ask
        self.say = say
        self.provider = provider or cfg.llm.provider
        self.provider_options = {**cfg.llm.options, **(provider_options or {})}
        self.observer = observer

        self.running = True
        self.ticket: str | None = None
        self.ctx: Context | None = None
        self.draft: str = ""
        self.saved = True
        self.out_path: Path = cfg.output_dir

        self.loop: AgentLoop | None = None
        self._llm = llm
        self._tools = tools
        self._stack = AsyncExitStack()

    async def __aenter__(self) -> Session:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self._stack.aclose()

    @property
    def usage(self):
        return self.loop.usage if self.loop else None

    # ---- lazily connect model + tools ------------------------------------

    async def _ensure_loop(self) -> AgentLoop:
        if self.loop:
            return self.loop
        llm = self._llm or create_provider(self.provider, **self.provider_options)
        tools = self._tools
        if tools is None:
            self.say("Connecting to tracker...")
            tools = await self._stack.enter_async_context(McpToolHost(self.servers))
            if not tools.specs():
                raise ConfigError(
                    "No tools are exposed. By default only read-only tools are; run `qa tools` "
                    "and adjust `expose` / `allow` for the server."
                )
        self.loop = AgentLoop(llm, tools, observer=self.observer)
        return self.loop

    # ---- actions used by commands ----------------------------------------

    async def start_refinement(self, ticket: str) -> None:
        if self.draft and not self.saved:
            if not await self.confirm("Replace the current unsaved draft?"):
                return
        loop = await self._ensure_loop()
        ctx = Context(system=refine.load_system_prompt())
        ctx.messages.append(
            Message(
                role="user",
                text=f"Refine this ticket: {ticket}\n(Treat it as an ID, key, or URL in the connected tracker.)",
            )
        )
        self.say("Fetching ticket and drafting...")
        draft = (await loop.run(ctx)).text
        # Only swap state in once the whole first pass succeeded.
        self.ctx, self.ticket, self.draft, self.saved = ctx, ticket, draft, False
        self.out_path = refine.default_output_path(self.cfg.output_dir, ticket)
        self.say("\n" + draft)

    async def revise(self, feedback: str) -> None:
        assert self.ctx and self.loop
        checkpoint = len(self.ctx.messages)
        self.ctx.messages.append(Message(role="user", text=feedback))
        self.say("Revising...")
        try:
            draft = (await self.loop.run(self.ctx)).text
        except Exception as e:  # keep the session and the last good draft alive
            del self.ctx.messages[checkpoint:]
            self.say(f"Revision failed: {e}\nYour last draft is unchanged; try again.")
            return
        self.draft, self.saved = draft, False
        self.say("\n" + draft)

    def save(self, path: str | None) -> Path:
        saved = refine.save(self.draft, Path(path) if path else self.out_path)
        self.saved = True
        return saved

    async def confirm(self, question: str) -> bool:
        answer = await self.ask(f"{question} [y/N] ")
        return bool(answer and answer.strip().lower().startswith("y"))

    # ---- the REPL --------------------------------------------------------

    async def run(self) -> None:
        self.say("Type /refine <ticket> to start, or /help. Ctrl-D saves and exits.")
        while self.running:
            line = await self.ask(PROMPT)
            if line is None:  # EOF behaves like /done
                await REGISTRY["done"].run(self, "")
                break
            line = line.strip()
            if not line:
                continue
            try:
                await self._dispatch(line)
            except Exception as e:  # the REPL must survive any single command failing
                self.say(f"error: {e}")

    async def _dispatch(self, line: str) -> None:
        if line.startswith("/"):
            name, _, arg = line[1:].partition(" ")
            cmd = REGISTRY.get(name)
            if cmd is None:
                self.say(f"Unknown command /{name}. Try /help.")
            else:
                await cmd.run(self, arg.strip())
        elif self.draft:
            await self.revise(line)
        else:
            self.say("No draft yet. Start with /refine <ticket>.")
