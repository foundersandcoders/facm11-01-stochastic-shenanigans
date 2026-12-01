"""Command line: `qa_harness`.

Interactive by default (/exit or Ctrl-D quits). With -p it runs one prompt and
exits, for scripts and CI.

Exit codes: 0 done, 1 error (config, API), 2 bad usage, 3 the agent stopped
before finishing (max_tokens, max_steps, refusal...).
"""

import argparse
import json
import logging
import os
import sys

import anthropic

from dotenv import load_dotenv

from harness.agent import Agent
from harness.approval import GatedTools, ask_in_terminal
from harness.mcp import build_toolbox
from harness.skills import SkillSession

EXIT_OK, EXIT_ERROR, EXIT_INCOMPLETE = 0, 1, 3


def parse_args(argv):
    parser = argparse.ArgumentParser(
        prog="qa_harness",
        description="Claude agent with MCP tools (Jira, Discord). "
        "Read-only tools run freely; tools that change data ask first.",
    )
    parser.add_argument(
        "-p", "--prompt",
        help="run this one prompt and exit ('-' reads it from stdin). "
        "Nobody is asked to approve writes, so they are refused unless --allow or --yolo permits them",
    )
    parser.add_argument(
        "--json", action="store_true",
        help="with -p: print one JSON object (result, stop_reason, tool_calls) instead of streaming text",
    )
    parser.add_argument(
        "--allow", action="append", default=[], metavar="PATTERN",
        help="run matching tools without asking, e.g. 'jira__*' (repeatable)",
    )
    parser.add_argument(
        "--deny", action="append", default=[], metavar="PATTERN",
        help="hide matching tools from the model entirely; beats --allow and --yolo (repeatable)",
    )
    parser.add_argument(
        "--yolo", action="store_true", help="run every tool without asking (except --deny)",
    )
    args = parser.parse_args(argv)
    if args.json and args.prompt is None:
        parser.error("--json needs -p/--prompt")
    return args


def main(argv=None):
    args = parse_args(argv)
    load_dotenv()  # reads ANTHROPIC_API_KEY and MCP credentials from the repo's .env
    logging.basicConfig(level=logging.WARNING, format="[%(name)s] %(message)s")
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("[error] ANTHROPIC_API_KEY is not set. Add it to .env (see .env.example).", file=sys.stderr)
        sys.exit(EXIT_ERROR)

    one_shot = args.prompt is not None
    prompt = sys.stdin.read().strip() if args.prompt == "-" else (args.prompt or "").strip()
    if one_shot and not prompt:
        print("[error] the prompt is empty.", file=sys.stderr)
        sys.exit(EXIT_ERROR)

    toolbox = build_toolbox()  # None when no MCP server is configured
    tools = None
    if toolbox is None:
        print("[mcp] no integrations configured; set JIRA_* / DISCORD_TOKEN in .env", file=sys.stderr)
    else:
        tools = GatedTools(
            toolbox,
            ask=None if one_shot else ask_in_terminal,
            allow=args.allow,
            deny=args.deny,
            yolo=args.yolo,
        )
        print(f"[mcp] tools: {sorted(d['name'] for d in tools.definitions())}", file=sys.stderr)
        print(f"[mcp] server logs: {toolbox.log_dir}", file=sys.stderr)
    try:
        agent = Agent(tools=tools)
        skills = SkillSession(agent)
        # TODO(STOS-5): call skills.choose(persona) from persona selection once that PR
        # lands, on the first choice and on every change. Until then no persona is
        # chosen, so only skills open to every persona (no assigned_roles) load.
        loaded = skills.choose(None)
        print(f"[skills] loaded: {[s.name for s in loaded] or 'none'}", file=sys.stderr)
        if one_shot:
            sys.exit(run_once(agent, tools, prompt, as_json=args.json))
        converse(agent)
    finally:
        if toolbox:
            toolbox.close()


def converse(agent):
    while True:
        try:
            prompt = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            return
        if prompt == "/exit":
            return
        if prompt:
            try:
                stop = agent.run(prompt, on_text=lambda t: print(t, end="", flush=True))
                if stop != "end_turn":
                    print(f"\n[stopped: {stop}]", file=sys.stderr)
            except anthropic.APIError as exc:  # bad key, rate limit, network...
                print(f"\n[error] {type(exc).__name__}: {exc}", file=sys.stderr)
            print()


def run_once(agent, tools, prompt, as_json):
    """Run one prompt; return the exit code."""
    chunks = []
    on_text = chunks.append if as_json else (lambda t: print(t, end="", flush=True))
    try:
        stop = agent.run(prompt, on_text=on_text)
    except anthropic.APIError as exc:
        print(f"[error] {type(exc).__name__}: {exc}", file=sys.stderr)
        return EXIT_ERROR
    if as_json:
        print(
            json.dumps(
                {
                    "result": "".join(chunks),
                    "stop_reason": stop,
                    "tool_calls": tools.history if tools else [],
                },
                ensure_ascii=False,
            )
        )
    else:
        print()
    if stop != "end_turn":
        print(f"[stopped: {stop}]", file=sys.stderr)
        return EXIT_INCOMPLETE
    return EXIT_OK


if __name__ == "__main__":
    main()
