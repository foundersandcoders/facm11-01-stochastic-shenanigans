"""Command line: `qa_harness [qa|dev]`.

The system prompt is harness/personas/<name>/system_prompt.md followed by
harness/personas/shared.md (rules for every persona), then the persona's skills
from harness/skills/ (see harness/skills/__init__.py). Interactive by default:
without the argument it asks for a persona (1, 2 or its name);
/exit or Ctrl-D quits; /use <persona> switches to a fresh conversation as the
other one. With -p it runs one prompt and exits, for scripts and CI; that
needs the persona argument.

Exit codes: 0 done, 1 error (config, API), 2 bad usage, 3 the agent stopped
before finishing (max_tokens, max_steps, refusal...).
"""

import argparse
import json
import logging
import os
import sys
from datetime import datetime
from pathlib import Path

import anthropic

from dotenv import dotenv_values, find_dotenv, load_dotenv

from harness.agent import MODEL, Agent
from harness.approval import GatedTools, ask_in_terminal
from harness.files import FileTools
from harness.mcp import build_toolbox
from harness.shell import ShellTools
from harness.skills import SKILLS_DIR, SkillTools, render_index
from harness.skills import load as load_skills
from harness.tools import CombinedTools
from harness.trace import NullTracer, Tracer, cleanup, default_trace_dir

EXIT_OK, EXIT_ERROR, EXIT_INCOMPLETE = 0, 1, 3
PERSONAS = {"qa": "QA Refinement Agent", "dev": "Developer Agent"}
PERSONAS_DIR = Path(__file__).parent / "personas"


def system_prompt(persona):
    """The persona's own prompt, then the rules every persona shares."""
    own = (PERSONAS_DIR / persona / "system_prompt.md").read_text(encoding="utf-8")
    shared = (PERSONAS_DIR / "shared.md").read_text(encoding="utf-8")
    return f"{own.rstrip()}\n\n{shared}"


def build_system(persona, skills):
    """System blocks: the persona prompt, then the skills index (names and
    descriptions). The cache breakpoint goes on the last block, so the whole
    prompt is one cached prefix."""
    blocks = [{"type": "text", "text": system_prompt(persona)}] + (render_index(skills) or [])
    blocks[-1]["cache_control"] = {"type": "ephemeral"}
    return blocks


def build_file_tools(protect=()):
    """File tools rooted at the directory qa_harness was started in. `protect`
    adds write-protected globs on top of the built-in ones (see harness/files.py)."""
    return FileTools(Path.cwd(), protect=protect)


def build_shell_tools():
    """The bash tool, run in the directory qa_harness was started in (see
    harness/shell.py). Commands never see what load_dotenv() loaded from the
    harness's .env, which is not always the .env of the folder they run in."""
    return ShellTools(Path.cwd(), hide=dotenv_names())


def dotenv_names():
    """Names of the variables in the .env that load_dotenv() reads. Must be
    called from this module: find_dotenv() searches up from the caller's file."""
    path = find_dotenv()
    return set(dotenv_values(path)) if path else set()


def new_agent(persona, toolbox=None, gate=GatedTools, files=None, tracer=NullTracer(), shell=None):
    """A fresh agent for the persona. Skills are re-read from disk every time, so a
    /use switch (or a restart) picks up the persona's current skills. The agent's
    tools are load_skill / load_template (if the persona has skills), then the
    file tools, then bash, then the MCP tools, all behind the approval gate."""
    print(f"[persona] {PERSONAS[persona]} ({persona})", file=sys.stderr)
    skills = load_skills(persona, SKILLS_DIR)
    print(f"[skills] available: {[s.name for s in skills] or 'none'}", file=sys.stderr)
    provider = CombinedTools(SkillTools(skills), files, shell, toolbox)
    tools = gate(provider) if provider.definitions() else None
    tracer.event(
        "agent_start",
        persona=persona,
        model=MODEL,
        skills=[s.name for s in skills],
        tools=[d["name"] for d in tools.definitions()] if tools else [],
    )
    return Agent(tools=tools, system=build_system(persona, skills), tracer=tracer)


def parse_args(argv):
    parser = argparse.ArgumentParser(
        prog="qa_harness",
        description="Claude agent with file tools, bash and MCP tools (Jira, Discord). "
        "Read-only tools run freely; tools that change data ask first.",
    )
    parser.add_argument(
        "persona", nargs="?", choices=list(PERSONAS),
        help="which agent to run; if omitted, a menu asks (-p needs it)",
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
    parser.add_argument(
        "--protect", action="append", default=[], metavar="GLOB",
        help="never let the agent write or edit matching files, e.g. 'docs/**' (repeatable); "
        ".env files, the harness itself, .git, pyproject.toml and uv.lock are always protected",
    )
    parser.add_argument(
        "--no-trace", dest="trace", action="store_false",
        help="don't write a trace file (by default every session is traced to "
        "$QA_HARNESS_TRACE_DIR or ~/.local/state/qa_harness/traces)",
    )
    args = parser.parse_args(argv)
    if args.json and args.prompt is None:
        parser.error("--json needs -p/--prompt")
    if args.prompt is not None and args.persona is None:
        parser.error(f"-p needs a persona: {' or '.join(PERSONAS)}")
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

    persona = args.persona or choose_persona()
    if persona is None:  # Ctrl-D at the menu
        return

    tracer = start_tracer(args, persona)
    try:
        session(args, persona, one_shot, prompt, tracer)
    except Exception as exc:  # the crash this trace exists for
        tracer.error("main", exc)
        if tracer.path:
            print(f"[trace] crashed; see {tracer.path}", file=sys.stderr)
        raise
    finally:
        tracer.close()


def start_tracer(args, persona):
    """Delete old traces (like Claude Code's cleanupPeriodDays), then return a
    Tracer for this session, or a NullTracer with --no-trace or if the trace
    file can't be opened."""
    directory = default_trace_dir()
    cleanup(directory, int(os.environ.get("QA_HARNESS_TRACE_RETENTION_DAYS", 30)))
    if not args.trace:
        return NullTracer()
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    try:
        tracer = Tracer(directory / f"{stamp}-{os.getpid()}-{persona}.jsonl")
    except OSError as exc:
        print(f"[trace] disabled, can't open trace file: {exc}", file=sys.stderr)
        return NullTracer()
    print(f"[trace] {tracer.path}", file=sys.stderr)
    return tracer


def session(args, persona, one_shot, prompt, tracer):
    toolbox = build_toolbox()  # None when no MCP server is configured
    if toolbox is None:
        print("[mcp] no integrations configured; set JIRA_* / DISCORD_TOKEN in .env", file=sys.stderr)
    else:
        print(f"[mcp] server logs: {toolbox.log_dir}", file=sys.stderr)

    files = build_file_tools(args.protect)
    if files is not None:
        print(f"[files] root: {files.root}", file=sys.stderr)
        print(f"[files] protected: {files.protected_summary()}", file=sys.stderr)

    shell = build_shell_tools()
    if shell is not None:
        print("[bash] read-only git runs freely; other commands ask; git commit/push and .env are refused", file=sys.stderr)

    def gate(provider):
        return GatedTools(
            provider,
            ask=None if one_shot else ask_in_terminal,
            allow=args.allow,
            deny=args.deny,
            yolo=args.yolo,
        )

    def make_agent(persona):
        return new_agent(persona, toolbox, gate, files, tracer, shell)

    try:
        agent = make_agent(persona)
        if one_shot:
            sys.exit(run_once(agent, prompt, as_json=args.json))
        converse(agent, make_agent)
    finally:
        if toolbox:
            toolbox.close()


def choose_persona():
    """Ask which persona to run, by number or name. Returns None on Ctrl-D."""
    names = list(PERSONAS)
    for i, name in enumerate(names, 1):
        print(f"  {i}. {name:<4} {PERSONAS[name]}", file=sys.stderr)
    while True:
        try:
            answer = input(f"Persona [1-{len(names)}]: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print(file=sys.stderr)
            return None
        if answer in PERSONAS:
            return answer
        if answer.isdigit() and 1 <= int(answer) <= len(names):
            return names[int(answer) - 1]


def converse(agent, make_agent):
    while True:
        try:
            prompt = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            return
        if prompt == "/exit":
            return
        if prompt.startswith("/use"):
            persona = prompt.removeprefix("/use").strip()
            if persona in PERSONAS:
                agent = make_agent(persona)  # fresh history and tools: personas never share one
            else:
                print(f"[error] usage: /use {'|'.join(PERSONAS)}", file=sys.stderr)
            continue
        if prompt:
            try:
                stop = agent.run(prompt, on_text=lambda t: print(t, end="", flush=True))
                if stop != "end_turn":
                    print(f"\n[stopped: {stop}]", file=sys.stderr)
            except anthropic.APIError as exc:  # bad key, rate limit, network...
                print(f"\n[error] {type(exc).__name__}: {exc}", file=sys.stderr)
            print()


def run_once(agent, prompt, as_json):
    """Run one prompt; return the exit code."""
    tools = agent.tools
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
