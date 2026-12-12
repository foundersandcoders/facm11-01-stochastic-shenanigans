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
from rich_argparse import RichHelpFormatter

from harness import adapters, env_check, ui
from harness.adapters.dependencies import SeenStore, startup_note
from harness import theme as themes
from harness.agent import MODEL, Agent
from harness.approval import GatedTools, ask_in_terminal
from harness.cache import CachedTools, DiskCache, cache_enabled, tool_policy
from harness.describe import describe
from harness.files import FileTools
from harness.mcp import build_toolbox
from harness.mutation_tools import MutationTools
from harness.pairwise_tools import PAIRWISE_SKILL, PairwiseTools
from harness.shell import ShellTools
from harness.skills import SKILLS_DIR, SkillTools, render_index
from harness.skills import load as load_skills
from harness.tools import CombinedTools
from harness.trace import NullTracer, Tracer, cleanup, default_trace_dir

EXIT_OK, EXIT_ERROR, EXIT_INCOMPLETE = 0, 1, 3
PERSONAS = {"qa": "Quality Assurance", "dev": "Software Engineering"}  # shorthand -> name shown
PERSONAS_DIR = Path(__file__).parent / "personas"
_theme_flag = False  # --theme was given: it overrides the switcher, so the picker doesn't offer it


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
    ui.set_header(PERSONAS[persona], files.root if files is not None else Path.cwd())
    ui.info("persona", f"{PERSONAS[persona]} ({persona})", "Working with", PERSONAS[persona])
    skills = load_skills(persona, SKILLS_DIR)
    names = [s.name for s in skills]
    ui.info("skills", f"available: {names or 'none'}", "Skills", ", ".join(names) or "none")
    others = ", ".join(key for key in PERSONAS if key != persona)
    ui.info("persona", None, "Switch role", f"type /use  (or /use {others})")
    mutation = MutationTools(files.root) if persona == "dev" and files is not None else None
    pairwise = PairwiseTools() if any(s.name == PAIRWISE_SKILL for s in skills) else None  # comes with its skill
    provider = CombinedTools(SkillTools(skills), files, shell, pairwise, mutation, toolbox)
    policy = tool_policy(getattr(toolbox, "servers", ()))
    if policy and cache_enabled():  # read-only lookups (docs) come from the cache when they can
        provider = CachedTools(provider, DiskCache(), policy)
    # ShowProgress sits inside the gate: the spinner names a tool only once it's approved.
    tools = gate(ui.ShowProgress(provider)) if provider.definitions() else None
    tracer.event(
        "agent_start",
        persona=persona,
        model=MODEL,
        skills=names,
        tools=[d["name"] for d in tools.definitions()] if tools else [],
    )
    agent = Agent(tools=tools, system=build_system(persona, skills), tracer=tracer)
    add_integrations_note(agent, persona, files.root if files is not None else Path.cwd(), toolbox, provider)
    return agent


def add_integrations_note(agent, persona, repo, toolbox, provider):
    """Tell the persona about packages and MCP servers that are new since the base
    branch (harness/adapters/dependencies.py), once: they are marked as seen when
    the note reaches the model."""
    seen = SeenStore()
    note = startup_note(
        persona, repo, adapters.get("dependencies"), seen, servers=getattr(toolbox, "servers", ())
    )
    if note is None:
        return
    ui.info("deps", note.text, "New integrations", ", ".join(i.name for i in note.integrations))
    agent.note = note.text
    agent.on_note_sent = lambda: seen.add(repo, [i.key for i in note.integrations])
    if os.environ.get("QA_HARNESS_DOCS_PREWARM") == "1":
        prewarm_docs(note, provider)


RESOLVE_TOOL = "context7__resolve-library-id"


def prewarm_docs(note, provider):
    """QA_HARNESS_DOCS_PREWARM=1: resolve the new integrations' library ids now,
    through the cache, so the agent's first lookups are free. Spends Context7
    calls on a miss, so it is off by default."""
    if not any(d["name"] == RESOLVE_TOOL for d in provider.definitions()):
        return
    for library in note.docs_to_resolve():
        provider.call(RESOLVE_TOOL, {"libraryName": library, "query": f"{library} documentation"})


def parse_args(argv):
    # --help is printed before --theme is read, so it uses QA_HARNESS_THEME or the user's theme file.
    RichHelpFormatter.styles.update(themes.load().styles_with_prefix("argparse."))
    parser = argparse.ArgumentParser(
        prog="qa_harness",
        formatter_class=RichHelpFormatter,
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
        "--plain", action="store_true",
        help="no colours or boxes in the terminal output (NO_COLOR=1 does the same)",
    )
    parser.add_argument(
        "--verbose", action="store_true",
        help="also show technical details at startup (MCP log folder, protected files, trace file)",
    )
    parser.add_argument(
        "--theme", metavar="NAME_OR_FILE",
        help=f"colour theme: a bundled name ({', '.join(themes.available())}) or a .yaml file; "
        f"default ${themes.ENV_VAR}, then your theme file, then {themes.DEFAULT}",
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
    ui.adopt_terminal_frame()  # the terminal hook may already show the loading screen
    args = parse_args(argv)
    if args.plain:
        ui.set_plain()
    ui.set_verbose(args.verbose)
    load_dotenv()  # reads ANTHROPIC_API_KEY, MCP credentials and QA_HARNESS_THEME from the repo's .env
    global _theme_flag
    _theme_flag = bool(args.theme)
    ui.use_theme(themes.load(args.theme, warn=lambda message: ui.status("theme", message)))
    logging.basicConfig(level=logging.WARNING, format="[%(name)s] %(message)s")
    settings = env_check.check()
    one_shot_or_plain = args.prompt is not None or ui.is_plain()
    if not settings.ok and one_shot_or_plain:  # no loading screen: say it on one line each
        for name in settings.missing_names:
            ui.status("error", f"{name} is not set. Add it to .env (see .env.example).")
        sys.exit(EXIT_ERROR)

    one_shot = args.prompt is not None
    prompt = sys.stdin.read().strip() if args.prompt == "-" else (args.prompt or "").strip()
    if one_shot and not prompt:
        ui.status("error", "the prompt is empty.")
        sys.exit(EXIT_ERROR)

    if not one_shot:
        ui.paint_terminal()  # interactive only; restored below and at exit
    toolbox = None
    leaving = False  # a normal exit (not an error): show "Logging off..." while closing
    try:
        # Interactive sessions open on a centred "Loading QA Harness..." screen
        # while the tools (MCP servers) start; the persona picker comes next.
        with ui.loading(enabled=not one_shot) as step:
            step(ui.wording("loading_settings", "Checking your settings"))
            if settings.ok:
                step(ui.wording("loading_tools", "Connecting to your tools"))
                toolbox, files, shell = start_tools(args)
        if not settings.ok:  # interactive: list what's missing, wait for the exit key
            ui.show_env_problems(settings)
            ui.wait_for_exit_key()
            leaving = True
            sys.exit(EXIT_ERROR)
        for integration, mode, gaps in settings.incomplete:
            ui.info("env", None, integration, f"not connected (missing {', '.join(gaps)})", keep=True)
        start_session(args, one_shot, prompt, toolbox, files, shell)
        leaving = not one_shot
    finally:
        with ui.logging_off(enabled=leaving) as step:
            step(ui.wording("logging_off_tools", "Closing your tools"))
            if toolbox:
                toolbox.close()
        ui.restore_terminal()


def start_session(args, one_shot, prompt, toolbox=None, files=None, shell=None):
    """Pick the persona, start the trace, run the session."""
    persona = args.persona or choose_persona(files.root if files is not None else Path.cwd())
    if persona is None:  # Ctrl-D at the menu
        return

    tracer = start_tracer(args, persona)
    try:
        session(args, persona, one_shot, prompt, tracer, toolbox, files, shell)
    except Exception as exc:  # the crash this trace exists for
        tracer.error("main", exc)
        if tracer.path:
            ui.status("trace", f"crashed; see {tracer.path}")
        raise
    finally:
        tracer.close()


def start_tracer(args, persona):
    """Delete old traces (like Claude Code's cleanupPeriodDays), then return a
    Tracer for this session, or a NullTracer with --no-trace or if the trace
    file can't be opened."""
    directory = default_trace_dir()
    cleanup(directory, int(os.environ.get("QA_HARNESS_TRACE_RETENTION_DAYS", 30)))
    if cache_enabled():
        DiskCache().cleanup()  # expired cache entries go at the same time
    if not args.trace:
        return NullTracer()
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    try:
        tracer = Tracer(directory / f"{stamp}-{os.getpid()}-{persona}.jsonl")
    except OSError as exc:
        ui.status("trace", f"disabled, can't open trace file: {exc}")
        return NullTracer()
    ui.info("trace", str(tracer.path), "Trace file", tracer.path, technical=True)
    return tracer


def session(args, persona, one_shot, prompt, tracer, toolbox=None, files=None, shell=None):
    """Build the persona's agent over the started tools, then run it."""

    def gate(provider):
        return GatedTools(
            provider,
            ask=None if one_shot else ask_in_terminal,
            allow=args.allow,
            deny=args.deny,
            yolo=args.yolo,
            before_call=ui.end_block,  # text after a tool call starts a new paragraph
        )

    def make_agent(persona):
        return new_agent(persona, toolbox, gate, files, tracer, shell)

    agent = make_agent(persona)
    ui.show_info()
    if one_shot:
        sys.exit(run_once(agent, prompt, as_json=args.json))
    converse(agent, make_agent, files.root if files is not None else Path.cwd(), PERSONAS[persona])
    ui.clear_screen()  # /exit or Ctrl-D: leave a clean terminal (styled mode only)


def start_tools(args):
    """Start the MCP servers and build the file and bash tools; queue their
    welcome-panel rows. Returns (toolbox, files, shell); any may be None."""
    toolbox = build_toolbox()  # None when no MCP server is configured
    if toolbox is None:
        ui.info(
            "mcp", "no integrations configured; set JIRA_* / DISCORD_TOKEN / CONTEXT7_API_KEY in .env",
            "Connected to", "nothing yet (add Jira, Discord or Context7 keys to .env)", keep=True,
        )
    else:
        ui.info("mcp", None, "Connected to", connected_systems(toolbox), keep=True)
        ui.info("mcp", f"server logs: {toolbox.log_dir}", "Server logs", toolbox.log_dir, technical=True, keep=True)

    files = build_file_tools(args.protect)
    if files is not None:
        # The folder is in the header bar, so the Session box only shows it with --verbose.
        ui.info("files", f"root: {files.root}", "Project folder", files.root, technical=True, keep=True)
        ui.info("files", f"protected: {files.protected_summary()}", "Protected", files.protected_summary(), technical=True, keep=True)

    shell = build_shell_tools()
    if shell is not None:
        ui.info(
            "bash", "read-only git runs freely; other commands ask; git commit/push and .env are refused",
            "Terminal commands", "read-only git runs freely, others ask first", keep=True,
        )
    return toolbox, files, shell


def connected_systems(toolbox):
    """'Jira, Discord': the MCP servers that offer tools, by their friendly names."""
    prefixes = dict.fromkeys(d["name"].partition("__")[0] for d in toolbox.definitions() if "__" in d["name"])
    names = [describe(f"{p}__x", {}).system for p in prefixes]
    return ", ".join(names) or "no tools available"


def choose_persona(path=None):
    """Ask which persona to run: arrow keys in a box when the terminal allows,
    otherwise by number or name. Returns None on Ctrl-D / Esc. The header bar
    (no profile yet) sits at the top of the screen while choosing."""
    path = path or Path.cwd()
    if ui.can_pick():  # full screen with the header bar, adapts to resizing
        return ui.pick(
            list((key, label) for key, label in PERSONAS.items()), header_path=path,
            theme_names=None if os.environ.get(themes.ENV_VAR) or _theme_flag else themes.switchable(),
        )
    ui.show_header(path)
    names = list(PERSONAS)
    ui.menu(ui.wording("picker_title", "What is your role?"), PERSONAS.items())
    while True:
        try:
            answer = input(f"Persona [1-{len(names)}]: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            ui.blank()
            return None
        if answer in PERSONAS:
            return answer
        if answer.isdigit() and 1 <= int(answer) <= len(names):
            return names[int(answer) - 1]


def converse(agent, make_agent, path=None, role=None):
    """The conversation loop. /use on its own opens the persona picker;
    /use <persona> switches directly. A switch redraws the screen. Your
    messages and the agent's replies (titled with the role) sit in chat
    bubbles: yours on the left, the agent's on the right."""
    while True:
        try:
            prompt = ui.ask_prompt().strip()
        except (EOFError, KeyboardInterrupt):
            prompt = "/exit"
            ui.blank()
        if prompt == "/exit":
            if wants_to_leave(agent):
                return
            continue
        if prompt.startswith("/use"):
            persona = prompt.removeprefix("/use").strip()
            if not persona:
                persona = choose_persona(path)
                if persona is None:  # cancelled: put the current session view back
                    ui.redraw_last_view()
                    continue
            if persona in PERSONAS:
                with ui.loading() as step:  # "Switching to <role>", at least 2 s
                    step(ui.wording("loading_switch", "Switching to {persona}", persona=PERSONAS[persona]))
                    agent = make_agent(persona)  # fresh history and tools: personas never share one
                role = PERSONAS[persona]
                ui.show_info()  # clears the screen: one banner, one info box
            else:
                ui.status("error", f"usage: /use {'|'.join(PERSONAS)}")
            continue
        if prompt:
            ui.show_user_message(prompt)
            try:
                with ui.reply(role) as reply:
                    stop = agent.run(prompt, on_text=reply.write)
                if stop != "end_turn":
                    ui.status(f"stopped: {stop}")
            except anthropic.APIError as exc:  # bad key, rate limit, network...
                ui.blank()
                ui.status("error", f"{type(exc).__name__}: {exc}")


def wants_to_leave(agent):
    """Leaving loses the conversation, so ask first when there is one."""
    if not getattr(agent, "messages", None):
        return True  # nothing said yet: nothing to lose
    return ui.confirm_exit()


def run_once(agent, prompt, as_json):
    """Run one prompt; return the exit code."""
    tools = agent.tools
    chunks = []
    try:
        if as_json:
            stop = agent.run(prompt, on_text=chunks.append)
        else:
            with ui.reply() as reply:
                stop = agent.run(prompt, on_text=reply.write)
    except anthropic.APIError as exc:
        ui.status("error", f"{type(exc).__name__}: {exc}")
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
    if stop != "end_turn":
        ui.status(f"stopped: {stop}")
        return EXIT_INCOMPLETE
    return EXIT_OK


if __name__ == "__main__":
    main()
