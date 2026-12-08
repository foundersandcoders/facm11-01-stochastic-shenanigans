"""The agent's `bash` tool: run a shell command in the project root.

A tool provider (definitions() / call() / is_read_only_call() / refusal()).
Like Pi's plan mode, a small allowlist of read-only git commands runs without
asking; every other command goes to the approval gate. Unlike a regex filter
over a shell string, an allowlisted command is split with shlex and run as an
argv list with no shell, and it must not contain any shell syntax, so
`git diff; rm -rf x` is never auto-run.

Refused outright, before the gate asks and even with --yolo:

- commands that name a secret file (`.env`, `.env.*`, except `.env.example`);
- git commands that change history, the index, the working tree or a remote
  (commit, push, reset, checkout...): the personas never commit or push.

Neither check is a security boundary (`sh -c "git commit"`, an alias or a
script can get around them); they stop mistakes, and anything they miss still
needs the user's approval. Every command runs with secrets removed from its
environment, so `env` cannot print the API keys the harness loaded from .env,
with stdin closed, a pager-free git, and a timeout.
"""

import os
import re
import shlex
import signal
import subprocess
from pathlib import Path

from dotenv import dotenv_values

from harness.files import is_secret

BASH = "bash"
DEFAULT_TIMEOUT = 120  # seconds
MAX_TIMEOUT = 600
OUTPUT_LIMIT = 30_000  # characters returned to the model (head and tail kept)

# Read-only git subcommands that run without approval.
SAFE_GIT = {
    "status", "diff", "log", "show", "blame", "ls-files", "rev-parse",
    "merge-base", "shortlog", "describe",
}
# `git branch` lists only with no arguments or these flags (-d/-D/-m would change refs).
SAFE_BRANCH_FLAGS = {"-a", "--all", "-r", "--remotes", "-v", "-vv", "--verbose", "--list", "--show-current"}
# Options that write files, run external programs or read outside the repo.
UNSAFE_GIT_ARGS = ("--output", "--ext-diff", "--no-index", "--textconv", "-O", "--open-files-in-pager")
# Git subcommands refused even when approved.
BLOCKED_GIT = {
    "commit", "push", "pull", "merge", "rebase", "reset", "revert", "cherry-pick", "am",
    "apply", "checkout", "switch", "restore", "stash", "add", "rm", "mv", "clean",
    "commit-tree", "update-ref", "filter-branch",
}
# Global git options that take a separate value: `git -C path status`.
GIT_OPTIONS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path"}

# Characters that mean something to a shell. Allowlisted commands run without one,
# so a command that uses them was meant for bash and goes to the gate instead.
SHELL_SYNTAX = re.compile(r"[;&|<>`$()\n]")
# Environment variables never passed to commands, besides everything in .env.
SECRET_NAME = re.compile(r"KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL|AUTH|COOKIE|SESSION|CLIENT_ID", re.I)
WORD = re.compile(r"""[^\s'"`;&|<>()=:]+""")

DEFINITION = {
    "name": BASH,
    "description": (
        "Run a bash command in the project root and return its output and exit code. "
        "Read-only git commands (git status, diff, log, show, blame, ls-files, rev-parse, "
        "merge-base, branch) run at once when written plainly, without pipes, redirects, "
        "globs or other shell syntax; any other command asks the user first. "
        "Commands that commit, push or otherwise change git history, and commands that "
        "touch .env files, are refused. Stdin is closed: do not run interactive commands."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "command": {"type": "string", "description": "The command, e.g. `git diff main...HEAD`"},
            "timeout": {
                "type": "integer",
                "minimum": 1,
                "maximum": MAX_TIMEOUT,
                "description": f"Seconds before the command is killed (default {DEFAULT_TIMEOUT})",
            },
        },
        "required": ["command"],
        "additionalProperties": False,
    },
}


class ShellTools:
    def __init__(self, root, env=None, hide=()):
        """`env`: the environment for commands (default os.environ), with
        secrets removed; see clean_env(). `hide`: more variable names to drop,
        e.g. everything the harness loaded from its own .env."""
        self.root = Path(root).resolve()
        self._env = clean_env(os.environ if env is None else env, self.root, hide)

    def definitions(self):
        return [DEFINITION]

    def is_read_only(self, name):
        return False  # depends on the command; see is_read_only_call()

    def is_read_only_call(self, name, arguments):
        return name == BASH and safe_argv(_command(arguments)) is not None

    def refusal(self, name, arguments):
        """Why this call is refused before anyone is asked, or None."""
        if name != BASH:
            return None
        command = _command(arguments)
        if not command.strip():
            return "bash needs a non-empty command"
        if secret := next((w for w in WORD.findall(command) if is_secret(w)), None):
            return f"Refused: {secret!r} is a secret file; the agent cannot read or change .env files."
        if sub := blocked_git(command):
            return (
                f"Refused: `git {sub}` changes the repository's history, index, working tree "
                "or remotes. The agent never does that; give the command to the person instead."
            )
        return None

    def call(self, name, arguments):
        """Returns (text, is_error). Never raises for bad input. Does not
        re-check refusal(): the approval gate does that before every call."""
        if name != BASH:
            return f"unknown tool {name!r}", True
        command = _command(arguments)
        if not command.strip():
            return "bash needs a non-empty command", True
        timeout = arguments.get("timeout", DEFAULT_TIMEOUT)
        if type(timeout) is not int or not 1 <= timeout <= MAX_TIMEOUT:
            return f"timeout must be a whole number of seconds from 1 to {MAX_TIMEOUT}", True
        argv = safe_argv(command)
        # Allowlisted git runs without a shell; anything else was approved as written.
        args = ["git", "--no-pager", *argv[1:]] if argv else ["bash", "-c", command]
        return self._run(args, timeout)

    def _run(self, args, timeout):
        try:
            process = subprocess.Popen(
                args,
                cwd=self.root,
                env=self._env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                start_new_session=True,  # so a timeout kills the whole process group
            )
        except OSError as exc:
            return f"could not start {args[0]}: {exc.strerror or exc}", True
        try:
            out, _ = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            _kill(process)
            out, _ = process.communicate()
            return _clip(out.decode("utf-8", "replace")) + f"\n(killed after {timeout}s)", True
        text = _clip(out.decode("utf-8", "replace")).rstrip("\n")
        code = process.returncode
        return (text + "\n" if text else "") + f"(exit code {code})", code != 0


def safe_argv(command):
    """The argv of an allowlisted read-only git command, or None."""
    if SHELL_SYNTAX.search(command):
        return None
    try:
        argv = shlex.split(command)
    except ValueError:
        return None
    if len(argv) < 2 or argv[0] != "git":
        return None
    sub, rest = argv[1], argv[2:]
    if any(arg.startswith(UNSAFE_GIT_ARGS) for arg in rest):
        return None
    if any(is_secret(arg) or is_secret(arg.rpartition(":")[2]) for arg in rest):
        return None
    if sub == "branch" and all(arg in SAFE_BRANCH_FLAGS for arg in rest):
        return argv
    return argv if sub in SAFE_GIT else None


def blocked_git(command):
    """The first blocked git subcommand anywhere in the command, or None.
    Best effort: splits on shell operators and skips git's global options."""
    for segment in re.split(r"&&|\|\||[;|&\n()`]|\$\(", command):
        try:
            words = shlex.split(segment)
        except ValueError:
            words = segment.split()
        for i, word in enumerate(words):
            if Path(word).name != "git":
                continue
            rest = iter(words[i + 1 :])
            for arg in rest:
                if arg in GIT_OPTIONS_WITH_VALUE:
                    next(rest, None)
                elif not arg.startswith("-"):
                    if arg in BLOCKED_GIT:
                        return arg
                    if arg == "branch" and set(words[i + 2 :]) & {"-d", "-D", "-m", "-M", "--delete", "--move", "-f", "--force"}:
                        return "branch (delete/move)"
                    break
    return None


def clean_env(env, root, hide=()):
    """A copy of `env` without the variables in `hide`, without those set in
    root/.env, and without anything whose name looks like a secret. Git and
    pagers are made non-interactive."""
    hidden = set(hide) | (set(dotenv_values(root / ".env")) if (root / ".env").is_file() else set())
    cleaned = {k: v for k, v in env.items() if k not in hidden and not SECRET_NAME.search(k)}
    cleaned.pop("GIT_EXTERNAL_DIFF", None)
    cleaned.update(GIT_PAGER="cat", PAGER="cat", GIT_TERMINAL_PROMPT="0")
    return cleaned


def _command(arguments):
    command = arguments.get("command") if isinstance(arguments, dict) else None
    return command if isinstance(command, str) else ""


def _kill(process):
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        process.kill()


def _clip(text):
    if len(text) <= OUTPUT_LIMIT:
        return text
    half = OUTPUT_LIMIT // 2
    skipped = len(text) - OUTPUT_LIMIT
    return f"{text[:half]}\n... ({skipped} characters cut) ...\n{text[-half:]}"
