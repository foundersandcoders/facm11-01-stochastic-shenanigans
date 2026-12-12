"""DependencyWatcher: new packages and MCP servers since the base branch."""

import json
import subprocess
from types import SimpleNamespace

import pytest

from harness import adapters
from harness.adapters.dependencies import (
    DefaultWatcher,
    Integration,
    ManifestDiff,
    McpServerDiff,
    SeenStore,
    default_base,
    package_from_command,
    startup_note,
)
from harness.mcp.base import MCPServer


def git(repo, *args):
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    path = tmp_path / "repo"
    path.mkdir()
    git(path, "init", "-q", "-b", "main")
    git(path, "config", "user.email", "t@example.com")
    git(path, "config", "user.name", "T")
    (path / "web").mkdir()
    (path / "web" / "package.json").write_text(json.dumps(
        {"dependencies": {"express": "^4.21.0"}, "devDependencies": {"vitest": "^3.0.0", "fast-check": "^0.6.0"}}
    ))
    (path / "pyproject.toml").write_text('[project]\nname = "x"\ndependencies = ["anthropic>=0.40"]\n')
    (path / ".mcp.json").write_text(json.dumps({"mcpServers": {"jira": {"command": "uvx", "args": ["mcp-atlassian"]}}}))
    git(path, "add", "-A")
    git(path, "commit", "-q", "-m", "base")
    git(path, "checkout", "-q", "-b", "feature")
    return path


def write_json(path, data):
    path.write_text(json.dumps(data))


def test_base_is_main_or_none(repo, tmp_path):
    assert default_base(repo) == "main"
    assert default_base(tmp_path) is None  # not a git repository


def test_added_packages_and_major_bumps_count_minor_bumps_dont(repo):
    write_json(repo / "web" / "package.json", {
        "dependencies": {"express": "^4.22.0", "react": "19.3.1"},
        "devDependencies": {"vitest": "^5.1.2", "fast-check": "^0.7.0"},
    })
    (repo / "pyproject.toml").write_text(
        '[project]\nname = "x"\ndependencies = ["anthropic>=0.40.1", "pypict[extra]==0.3.0 ; python_version>\'3.9\'"]\n'
        '[dependency-groups]\ndev = ["Hypothesis>=6.173", {include-group = "x"}]\n'
    )
    found = {(i.source, i.name): i for i in ManifestDiff().new_integrations(repo, "main")}
    assert set(found) == {
        ("web/package.json", "react"),
        ("web/package.json", "vitest"),
        ("web/package.json", "fast-check"),  # 0.x: a minor bump is breaking
        ("pyproject.toml", "pypict"),
        ("pyproject.toml", "hypothesis"),
    }
    assert found[("web/package.json", "vitest")].change == "major bump"
    assert found[("web/package.json", "vitest")].version == "5.1.2"
    assert found[("web/package.json", "react")].change == "added"


def test_without_a_base_every_package_is_new(repo):
    names = {i.name for i in ManifestDiff().new_integrations(repo, None)}
    assert {"express", "vitest", "fast-check", "anthropic"} <= names


def test_broken_manifests_and_node_modules_are_ignored(repo):
    (repo / "web" / "package.json").write_text("{not json")
    (repo / "web" / "node_modules" / "x").mkdir(parents=True)
    write_json(repo / "web" / "node_modules" / "x" / "package.json", {"dependencies": {"left-pad": "1"}})
    git(repo, "add", "-A", "-f")
    assert ManifestDiff().new_integrations(repo, "main") == []


def test_new_or_changed_repo_mcp_servers_count(repo):
    write_json(repo / ".mcp.json", {"mcpServers": {
        "jira": {"command": "uvx", "args": ["mcp-atlassian"]},
        "context7": {"command": "npx", "args": ["-y", "@upstash/context7-mcp@4.9.9"]},
    }})
    (repo / ".vscode").mkdir()
    write_json(repo / ".vscode" / "mcp.json", {"servers": {"pw": {"command": "npx", "args": ["@playwright/mcp@latest"]}}})
    found = McpServerDiff().new_integrations(repo, "main", servers=[])
    assert [(i.name, i.source, i.docs) for i in found] == [
        ("context7", ".mcp.json", ("@upstash/context7-mcp",)),
        ("pw", ".vscode/mcp.json", ("@playwright/mcp",)),
    ]


def test_harness_servers_carry_their_package_and_docs(repo):
    servers = [MCPServer("jira", "uvx", ["mcp-atlassian"], docs=["/websites/jira"])]
    [found] = McpServerDiff().new_integrations(repo, "main", servers=servers)
    assert (found.kind, found.source, found.docs) == ("mcp", "harness", ("mcp-atlassian", "/websites/jira"))


@pytest.mark.parametrize(("command", "args", "package"), [
    ("npx", ["-y", "@upstash/context7-mcp@4.9.9"], "@upstash/context7-mcp"),
    ("uvx", ["mcp-atlassian"], "mcp-atlassian"),
    ("/usr/local/bin/npx", ["-y", "mcp-discord"], "mcp-discord"),
    ("uv", ["tool", "run", "pkg==1.2"], "pkg"),
    ("pnpm", ["dlx", "some-mcp@2"], "some-mcp"),
    ("node", ["server.js"], ""),
    ("npx", ["-y"], ""),
])
def test_package_from_command(command, args, package):
    assert package_from_command(command, args) == package


# --- the note ---------------------------------------------------------------------------

class FakeWatcher:
    name, version = "fake", "1"

    def __init__(self, found):
        self.found = found

    def new_integrations(self, repo, base, servers=None):
        return self.found


PKG = Integration("package", "zod", "4.2", ("zod",), "package.json")
MCP = Integration("mcp", "context7", "context7:npx -y @upstash/context7-mcp", ("@upstash/context7-mcp",), "harness")


def test_packages_go_to_dev_only_and_servers_to_everyone(tmp_path):
    seen = SeenStore(tmp_path / "seen.json")
    dev = startup_note("dev", tmp_path, FakeWatcher([PKG, MCP]), seen, base="main")
    qa = startup_note("qa", tmp_path, FakeWatcher([PKG, MCP]), seen, base="main")
    assert dev.text.startswith("New since `main`, or newly switched on: package `zod@4.2`; MCP server `context7`")
    assert "docs-lookup" in dev.text
    assert [i.name for i in qa.integrations] == ["context7"]


def test_seen_integrations_are_not_announced_again(tmp_path):
    seen = SeenStore(tmp_path / "state" / "seen.json")
    note = startup_note("dev", tmp_path, FakeWatcher([PKG, MCP]), seen, base="main")
    seen.add(tmp_path, [i.key for i in note.integrations])
    assert startup_note("dev", tmp_path, FakeWatcher([PKG, MCP]), seen, base="main") is None
    other_repo = tmp_path / "other"
    other_repo.mkdir()
    assert startup_note("dev", other_repo, FakeWatcher([PKG]), seen, base="main") is not None


def test_a_broken_watcher_or_seen_file_never_breaks_start_up(tmp_path):
    class Broken(FakeWatcher):
        def new_integrations(self, *args, **kwargs):
            raise RuntimeError("bug")

    (tmp_path / "seen.json").write_text("{broken")
    seen = SeenStore(tmp_path / "seen.json")
    assert startup_note("dev", tmp_path, Broken([]), seen, base="main") is None
    assert startup_note("dev", tmp_path, FakeWatcher([PKG]), seen, base="main") is not None


def test_docs_to_resolve_skips_context7_ids(tmp_path):
    jira = Integration("mcp", "jira", "k", ("mcp-atlassian", "/websites/jira"), "harness")
    note = startup_note("dev", tmp_path, FakeWatcher([PKG, jira]), SeenStore(tmp_path / "s.json"), base="main")
    assert note.docs_to_resolve() == ["mcp-atlassian", "zod"]


def test_the_factory_gives_the_default_watcher():
    assert isinstance(adapters.get("dependencies", env={}), DefaultWatcher)


# --- the agent delivers the note once ------------------------------------------------------

def test_the_note_goes_with_the_first_prompt_only_then_is_marked_sent():
    from test_agent import FakeClient

    from harness.agent import Agent

    agent = Agent()
    agent.client = FakeClient()
    agent.client.reply("one")
    agent.client.reply("two")
    sent = []
    agent.note, agent.on_note_sent = "New since `main`: package `zod@4.2`.", lambda: sent.append(True)

    agent.run("first", on_text=lambda t: None)
    agent.run("second", on_text=lambda t: None)

    first, second = agent.messages[0]["content"], agent.messages[2]["content"]
    assert first[0]["text"].startswith("<harness-note>")
    assert "zod@4.2" in first[0]["text"]
    assert first[1] == {"type": "text", "text": "first"}
    assert second == "second"
    assert sent == [True]


def test_prewarm_resolves_library_names_through_the_provider(monkeypatch, tmp_path):
    from harness import __main__ as cli

    note = startup_note("dev", tmp_path, FakeWatcher([PKG]), SeenStore(tmp_path / "s.json"), base="main")
    calls = []
    provider = SimpleNamespace(
        definitions=lambda: [{"name": "context7__resolve-library-id"}],
        call=lambda name, arguments: calls.append((name, arguments)) or ("ok", False),
    )
    cli.prewarm_docs(note, provider)
    assert calls == [("context7__resolve-library-id", {"libraryName": "zod", "query": "zod documentation"})]
    calls.clear()
    cli.prewarm_docs(note, SimpleNamespace(definitions=lambda: [], call=provider.call))
    assert calls == []
