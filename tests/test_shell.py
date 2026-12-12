import shutil
import subprocess

import pytest

from harness.shell import BASH, ShellTools, blocked_git, clean_env, safe_argv

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    (root / "app.py").write_text("print('hi')\n")
    if shutil.which("git"):
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=root, check=True)
        subprocess.run(["git", "add", "."], cwd=root, check=True)
        subprocess.run([*git, "commit", "-qm", "first"], cwd=root, check=True)
        (root / "app.py").write_text("print('changed')\n")
    return root


@pytest.fixture
def shell(repo):
    return ShellTools(repo, env={"PATH": "/usr/bin:/bin"})


# --- the allowlist -----------------------------------------------------------


@pytest.mark.parametrize(
    "command",
    [
        "git status",
        "git diff",
        "git diff HEAD",
        "git diff main...HEAD -- app.py",
        "git log --oneline HEAD~3..HEAD",
        "git show HEAD:app.py",
        "git blame app.py",
        "git ls-files",
        "git merge-base HEAD origin/main",
        "git branch",
        "git branch --show-current",
        "git branch -a",
        "git diff -- '*.py'",
    ],
)
def test_read_only_git_runs_without_asking(shell, command):
    assert shell.is_read_only_call(BASH, {"command": command})


@pytest.mark.parametrize(
    "command",
    [
        "ls",
        "uv run pytest",
        "git diff | head",  # shell syntax: meant for bash, so it asks
        "git status; ls",
        "git status && ls",
        "git log > out.txt",
        "git diff $(echo HEAD)",
        "git diff `echo HEAD`",
        "git log --output=out.txt",  # writes a file
        "git diff --ext-diff",  # runs a program
        "git diff --no-index /etc/passwd app.py",  # reads outside the repo
        "git -C /elsewhere status",
        "git -c core.pager=sh status",
        "git branch new-branch",
        "git branch -D main",
        "git fetch",
        "git",
        "git diff 'unclosed",
        "/usr/bin/git status",
    ],
)
def test_anything_else_asks(shell, command):
    assert not shell.is_read_only_call(BASH, {"command": command})


def test_safe_argv_returns_the_split_command():
    assert safe_argv("git diff 'a b.py'") == ["git", "diff", "a b.py"]


# --- refusals ----------------------------------------------------------------


@pytest.mark.parametrize(
    "command",
    [
        "git commit -m x",
        "git push",
        "git push origin main --force",
        "git -C . commit -am x",
        "git -c user.name=x commit",
        "ls && git reset --hard",
        "echo $(git checkout main)",
        "/usr/bin/git stash",
        "git add .",
        "git rebase origin/main",
        "git branch -D main",
        "git clean -fdx",
    ],
)
def test_git_commands_that_change_the_repo_are_refused(shell, command):
    reason = shell.refusal(BASH, {"command": command})
    assert reason
    assert reason.startswith("Refused: `git ")


@pytest.mark.parametrize(
    "command",
    ["cat .env", "git show HEAD:.env", "cp .env /tmp/x", "grep KEY config/.env.local", "source .env"],
)
def test_commands_that_touch_secret_files_are_refused(shell, command):
    assert "secret file" in shell.refusal(BASH, {"command": command})


@pytest.mark.parametrize(
    "command",
    ["git status", "uv run pytest tests/", "cat .env.example", "git log --grep=commit", "npm test"],
)
def test_ordinary_commands_are_not_refused(shell, command):
    assert shell.refusal(BASH, {"command": command}) is None


def test_empty_command_is_refused(shell):
    assert shell.refusal(BASH, {"command": "  "})
    assert shell.refusal(BASH, {})


def test_blocked_git_names_the_subcommand():
    assert blocked_git("git status && git push") == "push"
    assert blocked_git("git log --grep=push") is None


# --- running -----------------------------------------------------------------


@needs_git
def test_runs_git_diff_and_reports_the_exit_code(shell):
    text, is_error = shell.call(BASH, {"command": "git diff"})

    assert not is_error
    assert "+print('changed')" in text
    assert text.endswith("(exit code 0)")


@needs_git
def test_allowlisted_git_runs_without_a_shell(shell, repo):
    text, _ = shell.call(BASH, {"command": "git log --format=%s"})
    assert "first" in text


def test_approved_commands_run_in_bash_in_the_root(shell, repo):
    text, is_error = shell.call(BASH, {"command": "pwd && echo hi | tr a-z A-Z"})

    assert not is_error
    assert text == f"{repo.resolve()}\nHI\n(exit code 0)"


def test_failing_command_is_an_error_with_its_output(shell):
    text, is_error = shell.call(BASH, {"command": "echo oops >&2; exit 3"})

    assert is_error
    assert text == "oops\n(exit code 3)"


def test_stdin_is_closed(shell):
    text, is_error = shell.call(BASH, {"command": "cat"})
    assert (text, is_error) == ("(exit code 0)", False)


def test_slow_commands_are_killed(shell):
    text, is_error = shell.call(BASH, {"command": "sleep 5", "timeout": 1})

    assert is_error
    assert text.endswith("(killed after 1s)")


@pytest.mark.parametrize("timeout", [0, 601, "10", 1.5, True])
def test_bad_timeout_is_an_error(shell, timeout):
    text, is_error = shell.call(BASH, {"command": "true", "timeout": timeout})
    assert is_error
    assert "timeout" in text


def test_long_output_keeps_head_and_tail(shell):
    text, _ = shell.call(BASH, {"command": "seq 1 20000"})

    assert text.startswith("1\n2\n")
    assert "characters cut" in text
    assert text.endswith("20000\n(exit code 0)")


def test_unknown_tool_is_an_error(shell):
    assert shell.call("nope", {}) == ("unknown tool 'nope'", True)


# --- environment -------------------------------------------------------------


def test_secrets_never_reach_commands(repo):
    (repo / ".env").write_text("JIRA_URL=https://x\nPLAIN=1\n")
    env = {"PATH": "/usr/bin:/bin", "ANTHROPIC_API_KEY": "sk", "JIRA_URL": "https://x", "PLAIN": "1", "HOME": "/h"}
    shell = ShellTools(repo, env=env)

    text, _ = shell.call(BASH, {"command": "env"})

    assert "ANTHROPIC_API_KEY" not in text
    assert "JIRA_URL" not in text  # set in .env, though its name looks harmless
    assert "PLAIN" not in text
    assert "HOME=/h" in text


def test_clean_env_makes_git_non_interactive(tmp_path):
    env = clean_env({"GIT_EXTERNAL_DIFF": "evil", "GITHUB_TOKEN": "t", "PATH": "/bin"}, tmp_path)

    assert env == {"PATH": "/bin", "GIT_PAGER": "cat", "PAGER": "cat", "GIT_TERMINAL_PROMPT": "0"}


def test_hidden_names_never_reach_commands(repo):
    env = {"PATH": "/usr/bin:/bin", "ATLASSIAN_SERVICE_CLIENT_ID": "id", "JIRA_URL": "https://x", "HOME": "/h"}
    shell = ShellTools(repo, env=env, hide={"JIRA_URL"})

    text, _ = shell.call(BASH, {"command": "env"})

    assert "JIRA_URL" not in text  # hidden: loaded from the harness's own .env
    assert "ATLASSIAN_SERVICE_CLIENT_ID" not in text  # looks like a credential
    assert "HOME=/h" in text


def test_bash_is_never_read_only_by_name(shell):
    assert not shell.is_read_only(BASH)
    assert [d["name"] for d in shell.definitions()] == [BASH]
