"""Command line entry point: ``qa-harness refine PROJ-123``."""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from . import refine as refine_mod
from .config import Config, ConfigError, McpServerConfig, load
from .llm import ProviderError, create_provider
from .loop import AgentLoop, Context, Event, HarnessError
from .mcp_tools import McpToolHost


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="qa-harness", description="Lightweight agentic QA harness.")
    p.add_argument("--config", type=Path, help="path to config TOML (default: ./qa-harness.toml)")
    sub = p.add_subparsers(dest="command", required=True)

    r = sub.add_parser("refine", help="refine acceptance criteria and test strategy for a ticket")
    r.add_argument("ticket", help="ticket ID, key, or URL (e.g. PROJ-123)")
    r.add_argument("--server", help="which [mcp.<name>] server to use (needed if several are configured)")
    r.add_argument("--provider", help="LLM provider (overrides config)")
    r.add_argument("--model", help="model name (overrides config)")
    r.add_argument("--out", type=Path, help="where to save the draft (default: qa-output/<ticket>.md)")
    r.add_argument("--no-interactive", action="store_true", help="print and save the first draft, then exit")
    r.add_argument("-v", "--verbose", action="store_true", help="trace each loop step to stderr")

    t = sub.add_parser("tools", help="show which MCP tools the model would be given")
    t.add_argument("--server", help="limit to one server")
    return p


def pick_servers(cfg: Config, name: str | None, *, allow_many: bool) -> list[McpServerConfig]:
    if not cfg.servers:
        raise ConfigError("No MCP servers configured. Copy qa-harness.example.toml to qa-harness.toml.")
    if name:
        if name not in cfg.servers:
            raise ConfigError(f"Unknown server {name!r}. Configured: {', '.join(cfg.servers)}")
        return [cfg.servers[name]]
    if len(cfg.servers) == 1 or allow_many:
        return list(cfg.servers.values())
    raise ConfigError(f"Several servers configured ({', '.join(cfg.servers)}); choose one with --server.")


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


async def cmd_refine(args: argparse.Namespace, cfg: Config) -> int:
    servers = pick_servers(cfg, args.server, allow_many=True)
    provider = create_provider(
        args.provider or cfg.llm.provider,
        **{**cfg.llm.options, **({"model": args.model} if args.model else {})},
    )
    out_path = args.out or refine_mod.default_output_path(cfg.output_dir, args.ticket)

    async with McpToolHost(servers) as tools:
        if not tools.specs():
            raise ConfigError(
                "No tools are exposed. By default only read-only tools are; run `qa-harness tools` "
                "and adjust `expose` / `allow` for the server."
            )
        loop = AgentLoop(provider, tools, observer=trace if args.verbose else None)
        ctx = Context(system=refine_mod.load_system_prompt())
        interactive = not args.no_interactive and sys.stdin.isatty()
        saved = await refine_mod.refine(
            args.ticket,
            loop,
            ctx,
            ask=_ask if interactive else None,
            say=print,
            out_path=out_path,
        )
    print(f"\nSaved: {saved}" if saved else "\nExited without saving.")
    print(f"Tokens in/out: {loop.usage.input_tokens}/{loop.usage.output_tokens}", file=sys.stderr)
    return 0


async def cmd_tools(args: argparse.Namespace, cfg: Config) -> int:
    servers = pick_servers(cfg, args.server, allow_many=True)
    async with McpToolHost(servers) as host:
        print("Exposed to the model:")
        for s in host.specs():
            print(f"  {s.name}")
        for server, hidden in host.hidden.items():
            if hidden:
                print(f"Hidden on {server} (not read-only, or denied): {', '.join(hidden)}")
    return 0


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    handler = {"refine": cmd_refine, "tools": cmd_tools}[args.command]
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
