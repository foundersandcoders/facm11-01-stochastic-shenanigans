"""DependencyWatcher: new packages and MCP servers, so the agent checks their docs.

"New" means new since the base branch (main), or new to this machine for the
harness's own MCP servers (setting CONTEXT7_API_KEY switches one on without any
code change). The default, DefaultWatcher, merges two checks:

- ManifestDiff: package.json and pyproject.toml in the working tree against the
  same files at the base branch. Added packages and major bumps count.
- McpServerDiff: the harness's own servers (harness.mcp.discover()), and the
  target repo's MCP configs (.mcp.json, .cursor/mcp.json, .vscode/mcp.json)
  against the base branch.

The "already seen" list is state, not cache (paths.state_dir()), so clearing the
cache never re-announces everything. See startup_note() for how the persona hears
about them.
"""

import json
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from harness import paths

try:
    import tomllib  # Python 3.11+
except ModuleNotFoundError:  # pragma: no cover (3.10: pyproject.toml is skipped)
    tomllib = None

MCP_CONFIGS = (".mcp.json", ".cursor/mcp.json", ".vscode/mcp.json")
MANIFESTS = ("package.json", "pyproject.toml")
JS_SECTIONS = ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies")
PEP508_NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[[^\]]*\])?\s*(.*)$")
VERSION_NUMBERS = re.compile(r"(\d+)(?:\.(\d+))?")


@dataclass(frozen=True)
class Integration:
    kind: str  # "package" | "mcp"
    name: str
    version: str = ""
    docs: tuple = ()  # library names or Context7 ids to look up
    source: str = ""  # where it was found: "demo/package.json", "harness", ".mcp.json"
    change: str = "added"  # "added" | "major bump"

    @property
    def key(self):
        return f"{self.kind}:{self.source}:{self.name}:{self.version}"

    def label(self):
        if self.kind == "package":
            text = f"package `{self.name}@{self.version}`" if self.version else f"package `{self.name}`"
            return text + (" (major upgrade)" if self.change == "major bump" else "")
        hint = f" (`{self.docs[0]}`)" if self.docs else ""
        return f"MCP server `{self.name}`{hint}"


class DependencyWatcher(Protocol):
    name: str
    version: str

    def new_integrations(self, repo: Path, base: str, servers=None) -> list[Integration]:
        """`servers`: the MCPServers the harness runs (None = discover them)."""


# --- git helpers (read-only) ---------------------------------------------------------

def _git(repo, *args):
    try:
        result = subprocess.run(
            ["git", "--no-pager", *args], cwd=repo, capture_output=True, text=True, timeout=15, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout if result.returncode == 0 else None


def default_base(repo):
    """The branch to compare against: origin's default branch, else main or master.
    None when repo isn't a git repository or has no such branch."""
    head = _git(repo, "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD")
    candidates = [head.strip()] if head and head.strip() else []
    candidates += ["origin/main", "main", "origin/master", "master"]
    for ref in candidates:
        if _git(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}") is not None:
            return ref
    return None


def _tracked(repo, names):
    """Tracked files whose name is in `names` (any folder), outside node_modules."""
    out = _git(repo, "ls-files", "-z")
    if out is None:
        return [n for n in names if (Path(repo) / n).is_file()]
    files = [f for f in out.split("\0") if f and Path(f).name in {Path(n).name for n in names}]
    return sorted(f for f in files if "node_modules/" not in f)


def _at_base(repo, base, path):
    return _git(repo, "show", f"{base}:{path}") if base else None


# --- versions ---------------------------------------------------------------------------

def _major(spec):
    """The part of a version spec whose change is breaking: '^5.1.2' -> (5,), '0.6.2' -> (0, 6)."""
    match = VERSION_NUMBERS.search(spec or "")
    if not match:
        return None
    major, minor = int(match.group(1)), match.group(2)
    return (0, int(minor)) if major == 0 and minor is not None else (major,)


def _clean_version(spec):
    match = re.search(r"\d+(?:\.\d+)*(?:[-+][0-9A-Za-z.-]+)?", spec or "")
    return match.group(0) if match else (spec or "").strip()


# --- ManifestDiff ------------------------------------------------------------------------

def _js_packages(text):
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return {}
    packages = {}
    for section in JS_SECTIONS:
        if isinstance(data.get(section), dict):
            packages.update({k: str(v) for k, v in data[section].items()})
    return packages


def _py_packages(text):
    if tomllib is None:
        return {}
    try:
        data = tomllib.loads(text)
    except (TypeError, ValueError):
        return {}
    requirements = list(data.get("project", {}).get("dependencies", []))
    for group in data.get("project", {}).get("optional-dependencies", {}).values():
        requirements += group
    for group in data.get("dependency-groups", {}).values():
        requirements += [r for r in group if isinstance(r, str)]  # skip {include-group = ...}
    packages = {}
    for requirement in requirements:
        match = PEP508_NAME.match(requirement.split(";")[0])
        if match:
            packages[match.group(1).lower().replace("_", "-")] = match.group(2).strip()
    return packages


def _parse_manifest(path, text):
    if text is None:
        return {}
    return _js_packages(text) if path.endswith("package.json") else _py_packages(text)


class ManifestDiff:
    name = "manifest-diff"
    version = "1"

    def new_integrations(self, repo, base, servers=None):
        found = []
        for path in _tracked(repo, MANIFESTS):
            try:
                now = _parse_manifest(path, (Path(repo) / path).read_text(encoding="utf-8"))
            except OSError:
                continue
            before = _parse_manifest(path, _at_base(repo, base, path))
            for package, spec in sorted(now.items()):
                old = before.get(package)
                if old is None:
                    change = "added"
                elif _major(spec) and _major(old) and _major(spec) > _major(old):
                    change = "major bump"
                else:
                    continue
                found.append(Integration("package", package, _clean_version(spec), (package,), path, change))
        return found


# --- McpServerDiff -------------------------------------------------------------------------

RUNNERS = (("uv", "tool", "run"), ("pnpm", "dlx"), ("npm", "exec"), ("npx",), ("uvx",), ("pnpx",), ("bunx",))


def package_from_command(command, args):
    """The npm or PyPI package a launch command runs, without its version:
    'npx -y @upstash/context7-mcp@4.9.9' -> '@upstash/context7-mcp', 'uvx mcp-atlassian' -> 'mcp-atlassian'.
    "" when the command isn't a package runner (node server.js, a binary...)."""
    words = [Path(command).name, *args]
    runner = next((r for r in RUNNERS if tuple(words[: len(r)]) == r), None)
    if runner is None:
        return ""
    for word in words[len(runner) :]:
        if word.startswith("-"):
            continue
        if word.startswith("@"):  # @scope/name@version
            scope, _, rest = word[1:].partition("/")
            return f"@{scope}/{rest.split('@')[0]}" if rest else ""
        return re.split(r"[@=<>~]", word)[0]
    return ""


def _server_key(name, command, args):
    return f"{name}:{' '.join([command, *args])}"


def _config_servers(text):
    try:
        data = json.loads(text) if text else {}
    except ValueError:
        return {}
    servers = data.get("mcpServers") or data.get("servers") or {}
    if not isinstance(servers, dict):
        return {}
    result = {}
    for name, spec in servers.items():
        if isinstance(spec, dict):
            command = str(spec.get("command") or spec.get("url") or "")
            args = [str(a) for a in spec.get("args") or [] if isinstance(a, (str, int))]
            result[name] = (command, args)
    return result


class McpServerDiff:
    name = "mcp-server-diff"
    version = "1"

    def new_integrations(self, repo, base, servers=None):
        if servers is None:  # prefer the running servers: discover() may fetch tokens
            from harness.mcp import discover

            servers = discover()
        return self._harness_servers(servers) + self._repo_servers(repo, base)

    def _harness_servers(self, servers):
        found = []
        for server in servers:
            package = package_from_command(server.command, server.args)
            docs = tuple(dict.fromkeys([p for p in (package,) if p] + list(server.docs)))
            found.append(Integration("mcp", server.name, _server_key(server.name, server.command, server.args), docs, "harness"))
        return found

    def _repo_servers(self, repo, base):
        found = []
        for path in MCP_CONFIGS:
            try:
                now = _config_servers((Path(repo) / path).read_text(encoding="utf-8"))
            except OSError:
                continue
            before = _config_servers(_at_base(repo, base, path))
            for name, (command, args) in sorted(now.items()):
                if before.get(name) == (command, args):
                    continue
                package = package_from_command(command, args)
                found.append(Integration("mcp", name, _server_key(name, command, args), (package,) if package else (), path))
        return found


@dataclass
class DefaultWatcher:
    """ManifestDiff + McpServerDiff."""

    checks: list = field(default_factory=lambda: [ManifestDiff(), McpServerDiff()])
    name: str = "default"
    version: str = "1"

    def new_integrations(self, repo, base, servers=None):
        return [i for check in self.checks for i in check.new_integrations(repo, base, servers)]


# --- "already seen" state and the start-up note -------------------------------------------------

class SeenStore:
    """Integrations already announced, per repository: <state_dir>/seen-integrations.json."""

    def __init__(self, path=None):
        self.path = Path(path) if path else paths.state_dir() / "seen-integrations.json"

    def _read(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def seen(self, repo):
        return set(self._read().get(str(Path(repo).resolve()), []))

    def add(self, repo, keys):
        data = self._read()
        repo_key = str(Path(repo).resolve())
        data[repo_key] = sorted(set(data.get(repo_key, [])) | set(keys))
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(data, indent=1), encoding="utf-8")
        except OSError:
            pass  # worst case: the note shows again next time


def for_persona(integrations, persona):
    """Packages go to the developer persona only; MCP servers to everyone (all get the tools)."""
    return [i for i in integrations if i.kind == "mcp" or persona == "dev"]


@dataclass
class StartupNote:
    text: str
    integrations: list

    def docs_to_resolve(self):
        """Library names (not Context7 ids, which start with '/') to pre-warm."""
        return sorted({d for i in self.integrations for d in i.docs if d and not d.startswith("/")})


def startup_note(persona, repo, watcher, seen, base=None, servers=None):
    """The note for the persona's first prompt, or None when nothing is new.
    Never raises: a broken check means no note, not a broken start-up."""
    base = base or default_base(repo)
    try:
        found = for_persona(watcher.new_integrations(repo, base, servers), persona)
    except Exception:  # noqa: BLE001 (a watcher bug must not stop the harness)
        return None
    already = seen.seen(repo)
    new = [i for i in dict.fromkeys(found) if i.key not in already]
    if not new:
        return None
    since = f"since `{base}`, or newly switched on" if base else "since you last ran the harness here"
    items = "; ".join(i.label() for i in new)
    text = (
        f"New {since}: {items}. Look up their docs with the docs-lookup skill before using them, "
        "for the version the repo uses."
    )
    return StartupNote(text, new)
