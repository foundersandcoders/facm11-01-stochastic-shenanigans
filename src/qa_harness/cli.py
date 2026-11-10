"""Command line entry point.

    qa                   start an interactive session, then use /refine, /save, /done ...
    qa refine PROJ-123   shortcut: start a session already refining that ticket
    qa tools             show which MCP tools the model would be given
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from .config import Config, ConfigError, McpServerConfig, load
from .llm import ProviderError
from .loop import Event, HarnessError
from .mcp_tools import McpToolHost
from .session import Session

# Flags are accepted before or after the subcommand; SUPPRESS lets either position win.
_SHARED_DEFAULTS = {"config": None, "server": None, "provider": None, "model": None, "verbose": False}


def _add_shared(p: argparse.ArgumentParser) -> None:
    s = argparse.SUPPRESS
    p.add_argument("--config", type=Path, default=s, help="path to config TOML (default: ./qa-harness.toml)")
    p.add_argument("--server", default=s, help="which [mcp.<name>] server to use (default: all configured)")
    p.add_argument("--provider", default=s, help="LLM provider (overrides config)")
    p.add_argument("--model", default=s, help="model name (overrides config)")
    p.add_argument("-v", "--verbose", action="store_true", default=s, help="trace each loop step to stderr")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="qa", description="Lightweight agentic QA harness.")
    _add_shared(p)
    sub = p.add_subparsers(dest="command")

    r = sub.add_parser("refine", help="start a session already refining this ticket")
    r.add_argument("ticket", help="ticket ID, key, or URL (e.g. PROJ-123)")
    r.add_argument("--out", type=Path, help="where to save the draft (default: qa-output/<ticket>.md)")
    r.add_argument("--no-interactive", action="store_true", help="print and save the first draft, then exit")
    _add_shared(r)

    t = sub.add_parser("tools", help="show which MCP tools the model would be given")
    _add_shared(t)
    return p


def pick_servers(cfg: Config, name: str | None) -> list[McpServerConfig]:
    if not cfg.servers:
        raise ConfigError("No MCP servers configured. Copy qa-harness.example.toml to qa-harness.toml.")
    if name:
        if name not in cfg.servers:
            raise ConfigError(f"Unknown server {name!r}. Configured: {', '.join(cfg.servers)}")
        return [cfg.servers[name]]
    return list(cfg.servers.values())


def trace(e: Event) -> None:
    d = e.data
    if e.kind == "llm_call":
        print(f"[step {d['step']}] calling model ({d['messages']} messages)", file=sys.stderr)
    elif e.kind == "llm_response":
        u = d["usage"]
        print(f"         -> stop={d['stop']} tokens in/out={u.input_tokens}/{u.output_tokens}", file=sys.stderr)
    elif e.kind == "tool_call":
        print(f"         tool: {d['name']} {d['input']}", file=sys.stderr)
    elif e.kind == "tool_result":
        flag = " ERROR" if d["is_error"] else ""
        print(f"         result: {d['chars']} chars{flag}", file=sys.stderr)
    elif e.kind == "sensor":
        print(f"         sensor {d['name']}: {d['problems']}", file=sys.stderr)


async def _ask(prompt: str) -> str | None:
    try:
        return await asyncio.to_thread(input, prompt)
    except EOFError:
        return None


async def cmd_session(args: argparse.Namespace, cfg: Config) -> int:
    ticket = getattr(args, "ticket", None)
    once = getattr(args, "no_interactive", False)
    out = getattr(args, "out", None)

    async with Session(
        cfg,
        pick_servers(cfg, args.server),
        ask=_ask,
        say=print,
        provider=args.provider,
        provider_options={"model": args.model} if args.model else None,
        observer=trace if args.verbose else None,
    ) as session:
        if ticket:
            await session.start_refinement(ticket)
            if out:
                session.out_path = out
            if once:
                print(f"\nSaved: {session.save(None)}")
                return 0
        await session.run()
        if session.usage:
            u = session.usage
            print(f"Tokens in/out: {u.input_tokens}/{u.output_tokens}", file=sys.stderr)
    return 0


async def cmd_tools(args: argparse.Namespace, cfg: Config) -> int:
    async with McpToolHost(pick_servers(cfg, args.server)) as host:
        print("Exposed to the model:")
        for s in host.specs():
            print(f"  {s.name}")
        for server, hidden in host.hidden.items():
            if hidden:
                print(f"Hidden on {server} (not read-only, or denied): {', '.join(hidden)}")
    return 0


def main(argv: list[str] | None = None) -> None:
    ns = build_parser().parse_args(argv)
    args = argparse.Namespace(**{**_SHARED_DEFAULTS, **vars(ns)})
    handler = cmd_tools if args.command == "tools" else cmd_session
    try:
        cfg = load(args.config)
        code = asyncio.run(handler(args, cfg))
    except (ConfigError, HarnessError, ProviderError) as e:
        print(f"error: {e}", file=sys.stderr)
        code = 1
    except KeyboardInterrupt:
        code = 130
    sys.exit(code)


if __name__ == "__main__":
    main()
