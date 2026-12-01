"""Command line: `qa_harness [qa|dev] [--ticket KEY]`.

Each session runs one use case (persona) from harness/use_cases.py, which fixes
the system prompt and the tools the model can see. Interactive by default
(/exit or Ctrl-D quits; /use <name> starts a fresh session as another persona).
With -p it runs one prompt and exits, for scripts and CI.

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
from harness.use_cases import USE_CASES, ScopedTools

EXIT_OK, EXIT_ERROR, EXIT_INCOMPLETE = 0, 1, 3


def parse_args(argv):
    parser = argparse.ArgumentParser(
        prog="qa_harness",
        description="Claude agent with MCP tools (Jira, Discord). Pick a use case: "
        + "; ".join(f"{uc.name} = {uc.summary}" for uc in USE_CASES.values())
        + ". Read-only tools run freely; tools that change data ask first.",
    )
    parser.add_argument(
        "use_case", nargs="?", choices=list(USE_CASES),
        help="which agent to run; interactive mode asks if omitted, -p requires it",
    )
    parser.add_argument(
        "-t", "--ticket", metavar="KEY",
        help="the ticket this session works on, e.g. PROJ-123",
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
        help="run matching tools without asking, e.g. 'jira__*' (repeatable). "
        "Cannot grant a tool the use case does not permit",
    )
    parser.add_argument(
        "--deny", action="append", default=[], metavar="PATTERN",
        help="hide matching tools from the model entirely; beats --allow and --yolo (repeatable)",
    )
    parser.add_argument(
        "--yolo", action="store_true", help="run every permitted tool without asking (except --deny)",
    )
    args = parser.parse_args(argv)
    if args.json and args.prompt is None:
        parser.error("--json needs -p/--prompt")
    if args.prompt is not None and args.use_case is None:
        parser.error(f"-p needs a use case: {' or '.join(USE_CASES)}")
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

    use_case = USE_CASES[args.use_case] if args.use_case else choose_use_case()
    if use_case is None:  # Ctrl-D at the menu
        return

    toolbox = build_toolbox()  # None when no MCP server is configured
    if toolbox is None:
        print("[mcp] no integrations configured; set JIRA_* / DISCORD_TOKEN in .env", file=sys.stderr)
    else:
        print(f"[mcp] server logs: {toolbox.log_dir}", file=sys.stderr)

    def new_session(use_case):
        """A fresh agent for this use case: its own history, prompt and tool scope."""
        tools = None
        if toolbox is not None:
            tools = GatedTools(
                ScopedTools(toolbox, use_case),
                ask=None if one_shot else ask_in_terminal,
                allow=args.allow,
                deny=args.deny,
                yolo=args.yolo,
            )
        target = f" on {args.ticket}" if args.ticket else ""
        print(f"[session] {use_case.title} ({use_case.name}){target}", file=sys.stderr)
        if tools is not None:
            print(f"[mcp] tools: {sorted(d['name'] for d in tools.definitions())}", file=sys.stderr)
        return Agent(tools=tools, system=use_case.system_prompt(args.ticket)), tools

    try:
        if one_shot:
            agent, tools = new_session(use_case)
            sys.exit(run_once(agent, tools, prompt, as_json=args.json))
        converse(new_session, use_case)
    finally:
        if toolbox:
            toolbox.close()


def choose_use_case():
    """Ask which use case to run. Returns None on Ctrl-D."""
    names = list(USE_CASES)
    print("Which agent?", file=sys.stderr)
    for i, uc in enumerate(USE_CASES.values(), 1):
        print(f"  {i}. {uc.name:<4} {uc.title}: {uc.summary}", file=sys.stderr)
    while True:
        try:
            answer = input(f"Use case [{'/'.join(names)}]: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print(file=sys.stderr)
            return None
        if answer in USE_CASES:
            return USE_CASES[answer]
        if answer.isdigit() and 1 <= int(answer) <= len(names):
            return USE_CASES[names[int(answer) - 1]]
        print(f"Type {' or '.join(names)}.", file=sys.stderr)


def converse(new_session, use_case):
    agent, _ = new_session(use_case)
    while True:
        try:
            prompt = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            return
        if prompt == "/exit":
            return
        words = prompt.split()
        if words and words[0] == "/use":
            if len(words) == 2 and words[1] in USE_CASES:
                # A new session, not a persona swap: history and tool scope reset.
                use_case = USE_CASES[words[1]]
                agent, _ = new_session(use_case)
            else:
                print(
                    f"[session] current: {use_case.name}. Start a new session with "
                    f"/use {' or /use '.join(USE_CASES)}",
                    file=sys.stderr,
                )
            continue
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
