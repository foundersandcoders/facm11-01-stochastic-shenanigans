import os

import pytest

import harness.__main__ as cli
from harness.skills import SKILLS_DIR as REPO_SKILLS_DIR
from skill_helpers import make_skill

REAL_BUILD_SHELL_TOOLS = cli.build_shell_tools  # the autouse fixture below replaces it


def test_bash_hides_what_the_harness_loaded_from_its_own_env(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # the project folder has no .env of its own
    monkeypatch.setattr(cli, "dotenv_names", lambda: {"JIRA_URL"})
    monkeypatch.setenv("JIRA_URL", "https://example.atlassian.net")
    monkeypatch.setenv("HARMLESS", "1")

    text, _ = REAL_BUILD_SHELL_TOOLS().call("bash", {"command": "env"})

    assert "JIRA_URL" not in text
    assert "HARMLESS=1" in text


class FakeAgent:
    def __init__(self):
        self.prompts = []
        self.tools = None
        self.created = []  # (tools, system) for every Agent the CLI builds

    def build(self, tools=None, system=None, tracer=None):
        """Stands in for the Agent constructor: records its arguments, returns self."""
        self.tools = tools
        self.tracer = tracer
        self.created.append((tools, system))
        return self

    def run(self, prompt, on_text):
        self.prompts.append(prompt)
        if prompt == "crash":
            raise RuntimeError("boom")
        on_text(f"echo:{prompt}")
        return "end_turn"


@pytest.fixture
def agent(monkeypatch):
    fake = FakeAgent()
    monkeypatch.setattr(cli, "Agent", fake.build)
    monkeypatch.setattr(cli, "build_toolbox", lambda: None)
    monkeypatch.setattr(cli, "load_dotenv", lambda: None)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    return fake


@pytest.fixture(autouse=True)
def trace_dir(tmp_path, monkeypatch):
    """Traces and the cache go to temp dirs, never the real ~/.local/state or ~/.cache."""
    directory = tmp_path / "traces"
    monkeypatch.setenv("QA_HARNESS_TRACE_DIR", str(directory))
    monkeypatch.setenv("QA_HARNESS_CACHE_DIR", str(tmp_path / "cache"))
    return directory


@pytest.fixture(autouse=True)
def no_file_tools(monkeypatch):
    """By default the CLI offers no file tools; the file-tools tests below turn them on."""
    monkeypatch.setattr(cli, "build_file_tools", lambda protect=(): None)


@pytest.fixture(autouse=True)
def no_shell_tools(monkeypatch):
    """By default the CLI offers no bash tool; the bash tests below turn it on."""
    monkeypatch.setattr(cli, "build_shell_tools", lambda: None)


@pytest.fixture(autouse=True)
def no_skills(tmp_path, monkeypatch):
    """By default the CLI sees no skills; the skills tests below add their own."""
    monkeypatch.setattr(cli, "SKILLS_DIR", tmp_path / "no-skills")


def feed(monkeypatch, *lines):
    """Make input() return these lines, then raise EOFError (Ctrl-D)."""
    it = iter(lines)

    def fake_input(_prompt=""):
        try:
            return next(it)
        except StopIteration:
            raise EOFError

    monkeypatch.setattr("builtins.input", fake_input)


def test_sends_prompts_to_agent_and_prints_reply(agent, monkeypatch, capsys):
    feed(monkeypatch, "hello", "/exit")

    cli.main(["qa"])

    assert agent.prompts == ["hello"]
    assert "echo:hello" in capsys.readouterr().out


def test_exit_stops_before_later_prompts(agent, monkeypatch):
    feed(monkeypatch, "/exit", "never sent")

    cli.main(["qa"])

    assert agent.prompts == []


def test_ctrl_d_quits(agent, monkeypatch):
    feed(monkeypatch, "one")

    cli.main(["qa"])  # returns instead of raising EOFError

    assert agent.prompts == ["one"]


def test_blank_input_is_ignored_and_prompts_are_stripped(agent, monkeypatch):
    feed(monkeypatch, "", "   ", "  hi  ", "/exit")

    cli.main(["qa"])

    assert agent.prompts == ["hi"]


def test_tells_the_user_when_no_mcp_integration_is_configured(agent, monkeypatch, capsys):
    feed(monkeypatch, "/exit")

    cli.main(["qa"])

    assert "no integrations configured" in capsys.readouterr().err


def test_missing_api_key_exits_with_a_clear_message(agent, monkeypatch, capsys):
    monkeypatch.delenv("ANTHROPIC_API_KEY")

    with pytest.raises(SystemExit) as exc:
        cli.main(["qa"])

    assert exc.value.code == 1
    assert "ANTHROPIC_API_KEY is not set" in capsys.readouterr().err


def test_api_error_is_reported_and_the_session_continues(agent, monkeypatch, capsys):
    import anthropic

    calls = []

    def run(prompt, on_text):
        calls.append(prompt)
        if prompt == "bad":
            raise anthropic.APIError("connection lost", request=None, body=None)

    agent.run = run
    feed(monkeypatch, "bad", "good", "/exit")

    cli.main(["qa"])

    assert calls == ["bad", "good"]
    assert "[error] APIError: connection lost" in capsys.readouterr().err


# --- one-shot mode (-p) -------------------------------------------------------

import json


def test_prompt_flag_runs_once_and_exits_zero(agent, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["qa", "-p", "  summarise A-1 "])

    assert exc.value.code == 0
    assert agent.prompts == ["summarise A-1"]
    assert "echo:summarise A-1" in capsys.readouterr().out


def test_prompt_dash_reads_stdin(agent, monkeypatch):
    import io

    monkeypatch.setattr("sys.stdin", io.StringIO("from a pipe\n"))

    with pytest.raises(SystemExit):
        cli.main(["qa", "-p", "-"])

    assert agent.prompts == ["from a pipe"]


def test_empty_prompt_is_an_error(agent, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["qa", "-p", "  "])

    assert exc.value.code == 1
    assert agent.prompts == []


def test_json_output_is_a_single_object_on_stdout(agent, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["qa", "-p", "hi", "--json"])

    assert exc.value.code == 0
    assert json.loads(capsys.readouterr().out) == {
        "result": "echo:hi",
        "stop_reason": "end_turn",
        "tool_calls": [],
    }


def test_json_without_prompt_is_a_usage_error(agent):
    with pytest.raises(SystemExit) as exc:
        cli.main(["qa", "--json"])

    assert exc.value.code == 2


def test_incomplete_run_exits_three(agent, capsys):
    agent.run = lambda prompt, on_text: "max_steps"

    with pytest.raises(SystemExit) as exc:
        cli.main(["qa", "-p", "hi"])

    assert exc.value.code == 3
    assert "[stopped: max_steps]" in capsys.readouterr().err


def test_api_error_in_one_shot_exits_one(agent, capsys):
    import anthropic

    def run(prompt, on_text):
        raise anthropic.APIError("connection lost", request=None, body=None)

    agent.run = run

    with pytest.raises(SystemExit) as exc:
        cli.main(["qa", "-p", "hi"])

    assert exc.value.code == 1
    assert "connection lost" in capsys.readouterr().err


# --- approval wiring ----------------------------------------------------------


class FakeToolbox:
    log_dir = "/tmp/logs"
    closed = False

    def definitions(self):
        return [{"name": n, "description": "", "input_schema": {}} for n in ("jira__get", "jira__create")]

    def is_read_only(self, name):
        return name == "jira__get"

    def call(self, name, arguments):
        return "ok", False

    def close(self):
        self.closed = True


@pytest.fixture
def toolbox(agent, monkeypatch):
    box = FakeToolbox()
    seen = {}
    monkeypatch.setattr(cli, "build_toolbox", lambda: box)

    def build(tools=None, system=None, tracer=None):
        seen.setdefault("tools", tools)
        return agent.build(tools, system, tracer)

    monkeypatch.setattr(cli, "Agent", build)
    box.seen = seen
    return box


def test_interactive_mode_asks_before_writes(toolbox, monkeypatch):
    feed(monkeypatch, "/exit")

    cli.main(["qa"])

    tools = toolbox.seen["tools"]
    assert tools._ask is cli.ask_in_terminal
    assert toolbox.closed


def test_one_shot_mode_never_asks_and_respects_flags(toolbox):
    with pytest.raises(SystemExit):
        cli.main(["qa", "-p", "hi", "--allow", "jira__*", "--deny", "jira__create"])

    tools = toolbox.seen["tools"]
    assert tools._ask is None
    assert [d["name"] for d in tools.definitions()] == ["jira__get"]
    assert toolbox.closed


def test_json_lists_the_tool_calls(toolbox, agent, capsys):
    def run(prompt, on_text):
        toolbox.seen["tools"].call("jira__create", {"summary": "x"})
        on_text("refused")
        return "end_turn"

    agent.run = run

    with pytest.raises(SystemExit):
        cli.main(["qa", "-p", "make one", "--json"])

    assert json.loads(capsys.readouterr().out)["tool_calls"] == [
        {"name": "jira__create", "arguments": {"summary": "x"}, "ran": False, "is_error": True}
    ]


# --- personas -----------------------------------------------------------------


@pytest.fixture
def systems(agent, monkeypatch):
    """The system prompt of every Agent the CLI creates."""
    seen = []

    def build(tools=None, system=None, tracer=None):
        seen.append(system)
        return agent.build(tools, system, tracer)

    monkeypatch.setattr(cli, "Agent", build)
    return seen


prompt_for = cli.system_prompt


def persona_texts(systems):
    """The persona prompt (first system block) of each agent created."""
    return [system[0]["text"] for system in systems]


@pytest.mark.parametrize("persona", list(cli.PERSONAS))
def test_persona_prompt_then_shared_rules_become_the_system_prompt(persona, systems, monkeypatch):
    feed(monkeypatch, "/exit")

    cli.main([persona])

    own = (cli.PERSONAS_DIR / persona / "system_prompt.md").read_text(encoding="utf-8")
    shared = (cli.PERSONAS_DIR / "shared.md").read_text(encoding="utf-8")
    assert persona_texts(systems) == [prompt_for(persona)]
    assert systems[0][0]["text"].startswith("# You are the ")  # the on-screen name (PERSONAS) may differ
    assert systems[0][0]["text"] == f"{own.rstrip()}\n\n{shared}"
    assert "## Missing tools" in systems[0][0]["text"]


def test_use_switches_to_a_fresh_agent(systems, monkeypatch, capsys):
    feed(monkeypatch, "/use dev", "/use ops", "/exit")

    cli.main(["qa"])

    assert persona_texts(systems) == [prompt_for("qa"), prompt_for("dev")]
    assert "usage: /use qa|dev" in capsys.readouterr().err


@pytest.mark.parametrize("answer", ["2", "dev"])
def test_without_a_persona_a_menu_asks_by_number_or_name(answer, systems, agent, monkeypatch, capsys):
    feed(monkeypatch, "nope", answer, "hi", "/exit")

    cli.main([])

    assert persona_texts(systems) == [prompt_for("dev")]
    assert agent.prompts == ["hi"]
    assert "2. dev  Software Engineering" in capsys.readouterr().err


def test_ctrl_d_at_the_menu_quits(systems, monkeypatch):
    feed(monkeypatch)

    cli.main([])

    assert systems == []


def test_one_shot_needs_a_persona(agent):
    with pytest.raises(SystemExit) as exc:
        cli.main(["-p", "hi"])

    assert exc.value.code == 2
    assert agent.prompts == []


# --- skills -------------------------------------------------------------------


@pytest.fixture
def skills_dir(tmp_path, monkeypatch):
    root = tmp_path / "skills"
    make_skill(root, "shared")
    make_skill(root, "qa-only", assigned_roles="qa", template="tickets")
    make_skill(root, "dev-only", assigned_roles="dev")
    monkeypatch.setattr(cli, "SKILLS_DIR", root)
    return root


def index_of(system):
    """The skills index block's text, or None."""
    texts = [b["text"] for b in system if b["text"].startswith("## Skills")]
    return texts[0] if texts else None


def tool_names(tools):
    return [d["name"] for d in tools.definitions()] if tools else []


def enum(tools, name):
    [d] = [d for d in tools.definitions() if d["name"] == name]
    return d["input_schema"]["properties"]["name"]["enum"]


def test_skills_index_follows_the_persona_prompt(skills_dir, systems, monkeypatch, capsys):
    feed(monkeypatch, "/exit")

    cli.main(["qa"])

    [system] = systems
    assert system[0]["text"] == prompt_for("qa")
    assert index_of(system).endswith("- qa-only: What qa-only does\n- shared: What shared does")
    assert "Do the thing." not in index_of(system)  # bodies come from load_skill
    assert "[skills] available: ['qa-only', 'shared']" in capsys.readouterr().err


def test_one_cache_breakpoint_on_the_last_system_block(skills_dir, systems, monkeypatch):
    feed(monkeypatch, "/exit")

    cli.main(["qa"])

    [system] = systems
    assert system[-1]["cache_control"] == {"type": "ephemeral"}
    assert all("cache_control" not in b for b in system[:-1])


def test_skill_tools_come_first_and_are_gated(skills_dir, agent, monkeypatch):
    feed(monkeypatch, "/exit")

    cli.main(["qa"])

    tools = agent.tools
    assert isinstance(tools, cli.GatedTools)
    assert tool_names(tools) == ["load_skill", "load_template"]
    assert enum(tools, "load_skill") == ["qa-only", "shared"]
    assert enum(tools, "load_template") == [
        "tickets/bug",
        "tickets/chore",
        "tickets/story",
        "tickets/task",
    ]


def test_skill_tools_run_without_approval_in_one_shot_mode(skills_dir, agent, capsys):
    def run(prompt, on_text):
        text, is_error = agent.tools.call("load_skill", {"name": "shared"})
        on_text(text)
        return "end_turn"

    agent.run = run

    with pytest.raises(SystemExit) as exc:
        cli.main(["qa", "-p", "go", "--json"])

    assert exc.value.code == 0
    out = json.loads(capsys.readouterr().out)
    assert out["result"] == '<skill name="shared">\nDo the thing.\n</skill>'
    assert out["tool_calls"] == [
        {"name": "load_skill", "arguments": {"name": "shared"}, "ran": True, "is_error": False}
    ]


def test_skill_tools_sit_before_mcp_tools(skills_dir, toolbox, agent, monkeypatch):
    feed(monkeypatch, "/exit")

    cli.main(["qa"])

    assert tool_names(toolbox.seen["tools"]) == ["load_skill", "load_template", "jira__get", "jira__create"]


def test_deny_hides_the_skill_tools(skills_dir, agent):
    with pytest.raises(SystemExit):
        cli.main(["qa", "-p", "hi", "--deny", "load_*"])

    assert agent.tools is not None
    assert tool_names(agent.tools) == []


def test_use_rebuilds_index_and_tools_for_the_new_persona(skills_dir, agent, systems, monkeypatch):
    feed(monkeypatch, "/use dev", "/exit")

    cli.main(["qa"])

    (qa_tools, qa_system), (dev_tools, dev_system) = agent.created
    assert enum(qa_tools, "load_skill") == ["qa-only", "shared"]
    assert enum(dev_tools, "load_skill") == ["dev-only", "shared"]
    assert tool_names(dev_tools) == ["load_skill"]  # dev's skills name no template
    assert "dev-only" in index_of(dev_system)
    assert "qa-only" not in index_of(dev_system)


def test_use_reloads_skills_from_disk(skills_dir, agent, monkeypatch):
    feed(monkeypatch, "/use dev", "/exit")
    real_load = cli.load_skills

    def load_then_edit(persona, root):
        skills = real_load(persona, root)
        (skills_dir / "dev-only" / "SKILL.md").write_text(
            "---\nname: dev-only\ndescription: Edited\nmetadata:\n  assigned_roles: dev\n---\nEdited body\n"
        )
        return skills

    monkeypatch.setattr(cli, "load_skills", load_then_edit)

    cli.main(["qa"])

    _, (dev_tools, dev_system) = agent.created
    assert "- dev-only: Edited" in index_of(dev_system)
    assert dev_tools.call("load_skill", {"name": "dev-only"})[0] == (
        '<skill name="dev-only">\nEdited body\n</skill>'
    )


def test_persona_without_skills_gets_only_its_prompt_and_no_tools(agent, systems, monkeypatch, capsys):
    feed(monkeypatch, "/exit")

    cli.main(["dev"])

    assert systems == [
        [{"type": "text", "text": prompt_for("dev"), "cache_control": {"type": "ephemeral"}}]
    ]
    assert agent.tools is None
    assert "[skills] available: none" in capsys.readouterr().err


def test_the_repos_jira_create_ticket_skill(agent, monkeypatch):
    monkeypatch.setattr(cli, "SKILLS_DIR", REPO_SKILLS_DIR)
    feed(monkeypatch, "/use dev", "/exit")

    cli.main(["qa"])

    for tools, system in agent.created:  # open to every persona
        assert "- jira-create-ticket:" in index_of(system)
        text, is_error = tools.call("load_skill", {"name": "jira-create-ticket"})
        assert not is_error
        assert "load_template" in text
        assert tools.call("load_template", {"name": "tickets/story"})[0].startswith("# [Story]")


# --- file tools (STOS-10) ----------------------------------------------------

FILE_TOOLS = ["read_file", "list_files", "search_files", "write_file", "edit_file"]


@pytest.fixture
def file_root(tmp_path, monkeypatch):
    root = tmp_path / "project"
    root.mkdir()
    (root / "app.py").write_text("print('hi')\n")
    monkeypatch.setattr(
        cli, "build_file_tools", lambda protect=(): cli.FileTools(root, protect=protect)
    )
    return root


def test_file_tools_sit_between_skill_and_mcp_tools(skills_dir, file_root, toolbox, monkeypatch, capsys):
    feed(monkeypatch, "/exit")

    cli.main(["qa"])

    assert tool_names(toolbox.seen["tools"]) == (
        ["load_skill", "load_template"] + FILE_TOOLS + ["jira__get", "jira__create"]
    )
    assert f"[files] root: {file_root.resolve()}" in capsys.readouterr().err


def test_one_shot_reads_freely_but_refuses_unapproved_writes(file_root, agent):
    results = []

    def run(prompt, on_text):
        results.append(agent.tools.call("read_file", {"path": "app.py"}))
        results.append(agent.tools.call("write_file", {"path": "app.py", "content": "x"}))
        return "end_turn"

    agent.run = run

    with pytest.raises(SystemExit):
        cli.main(["qa", "-p", "go"])

    (read, read_error), (write, write_error) = results
    assert (read, read_error) == ("1\tprint('hi')", False)
    assert write_error
    assert "--allow 'write_file'" in write
    assert (file_root / "app.py").read_text() == "print('hi')\n"



def test_protect_flag_blocks_writes_even_when_approved(file_root, agent):
    (file_root / "docs").mkdir()
    (file_root / "docs" / "spec.md").write_text("# Spec\n")
    results = []

    def run(prompt, on_text):
        results.append(agent.tools.call("read_file", {"path": "docs/spec.md"}))
        results.append(agent.tools.call("write_file", {"path": "docs/spec.md", "content": "x"}))
        results.append(agent.tools.call("write_file", {"path": "app.py", "content": "x"}))
        return "end_turn"

    agent.run = run

    with pytest.raises(SystemExit):
        cli.main(["qa", "-p", "go", "--yolo", "--protect", "docs/**"])

    (read_text, read_error), (blocked, blocked_error), (_, app_error) = results
    assert not read_error
    assert "# Spec" in read_text
    assert blocked_error
    assert "matches --protect 'docs/**'" in blocked
    assert not app_error  # --yolo approves writes that are not protected
    assert (file_root / "docs" / "spec.md").read_text() == "# Spec\n"
    assert (file_root / "app.py").read_text() == "x"


def test_start_up_lists_the_protected_paths(file_root, agent, monkeypatch, capsys):
    feed(monkeypatch, "/exit")

    cli.main(["qa", "--protect", "docs/**"])

    banner = capsys.readouterr().err
    assert "[files] protected: .env* (no read)" in banner
    assert ".* (dotted)" in banner
    assert "pyproject.toml, uv.lock, docs/**" in banner


# --- tracing --------------------------------------------------------------------


def trace_events(directory):
    [path] = directory.glob("*.jsonl")
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_sessions_are_traced_by_default(agent, trace_dir, capsys):
    with pytest.raises(SystemExit):
        cli.main(["dev", "-p", "hi"])

    [event] = trace_events(trace_dir)  # the fake agent writes nothing itself
    assert event["event"] == "agent_start"
    assert event["persona"] == "dev"
    assert agent.tracer is not None
    assert f"[trace] {trace_dir}" in capsys.readouterr().err


def test_no_trace_writes_nothing(agent, trace_dir):
    with pytest.raises(SystemExit):
        cli.main(["dev", "-p", "hi", "--no-trace"])

    assert not trace_dir.exists()


def test_a_crash_is_traced_with_its_traceback(agent, trace_dir, monkeypatch, capsys):
    feed(monkeypatch, "crash")

    with pytest.raises(RuntimeError):
        cli.main(["dev"])

    error = [e for e in trace_events(trace_dir) if e["event"] == "error"][-1]
    assert error["where"] == "main"
    assert error["type"] == "RuntimeError"
    assert "boom" in error["traceback"]
    assert "[trace] crashed; see" in capsys.readouterr().err


def old_trace(trace_dir, name, days):
    import os
    import time

    trace_dir.mkdir(parents=True, exist_ok=True)
    path = trace_dir / f"{name}.jsonl"
    path.write_text("{}\n")
    then = time.time() - days * 86400
    os.utime(path, (then, then))
    return path


def test_startup_removes_old_traces_even_with_no_trace(agent, trace_dir, monkeypatch):
    monkeypatch.setenv("QA_HARNESS_TRACE_RETENTION_DAYS", "7")
    old, recent = old_trace(trace_dir, "old", 8), old_trace(trace_dir, "recent", 6)

    with pytest.raises(SystemExit):
        cli.main(["dev", "-p", "hi", "--no-trace"])

    assert not old.exists()
    assert recent.exists()


def test_an_unwritable_trace_dir_does_not_stop_the_harness(agent, tmp_path, monkeypatch, capsys):
    blocker = tmp_path / "a-file"
    blocker.write_text("")
    monkeypatch.setenv("QA_HARNESS_TRACE_DIR", str(blocker / "traces"))

    with pytest.raises(SystemExit) as exc:
        cli.main(["dev", "-p", "hi"])

    assert exc.value.code == 0
    assert "[trace] disabled" in capsys.readouterr().err


# --- bash tool ---------------------------------------------------------------


@pytest.fixture
def shell_root(file_root, monkeypatch):
    monkeypatch.setattr(cli, "build_shell_tools", lambda: cli.ShellTools(file_root, env={"PATH": os.environ["PATH"]}))
    return file_root


def test_bash_sits_between_file_and_mcp_tools(skills_dir, shell_root, toolbox, monkeypatch, capsys):
    feed(monkeypatch, "/exit")

    cli.main(["qa"])

    assert tool_names(toolbox.seen["tools"]) == (
        ["load_skill", "load_template"] + FILE_TOOLS + ["bash", "jira__get", "jira__create"]
    )
    assert "[bash]" in capsys.readouterr().err


def test_one_shot_runs_read_only_git_but_not_unapproved_or_blocked_commands(shell_root, agent):
    results = {}

    def run(prompt, on_text):
        for command in ("git status", "ls", "git commit -m x"):
            results[command] = agent.tools.call("bash", {"command": command})
        return "end_turn"

    agent.run = run
    with pytest.raises(SystemExit):
        cli.main(["dev", "-p", "go"])

    assert "(exit code" in results["git status"][0]  # it ran (shell_root is not a repo)
    assert results["ls"] == (
        "Not run: bash can change data and was not approved. "
        "Tell the user to rerun with --allow 'bash' (or --yolo) to permit it.",
        True,
    )
    assert results["git commit -m x"][0].startswith("Refused: `git commit`")
