import pytest

import harness.files
from harness.files import HARNESS_DIR, LIST_LIMIT, READ_LIMIT, SEARCH_LIMIT, FileTools, is_secret


@pytest.fixture
def root(tmp_path):
    project = tmp_path / "project"
    (project / "pkg").mkdir(parents=True)
    (project / "README.md").write_text("# Demo\nHello world\n")
    (project / "pkg" / "app.py").write_text("def main():\n    return 'Hello'\n")
    (project / "pkg" / "util.py").write_text("X = 1\nY = 1\n")
    (project / ".git").mkdir()
    (project / ".git" / "config").write_text("Hello from git\n")
    (project / "image.bin").write_bytes(b"\xff\xfe\x00Hello")
    (tmp_path / "secret.txt").write_text("outside\n")
    return project


@pytest.fixture
def tools(root):
    return FileTools(root)


def ok(result):
    text, is_error = result
    assert not is_error, text
    return text


def err(result):
    text, is_error = result
    assert is_error, text
    return text


# --- definitions -----------------------------------------------------------

def test_definitions_and_read_only_split(tools):
    names = [d["name"] for d in tools.definitions()]

    assert names == ["read_file", "list_files", "search_files", "write_file", "edit_file"]
    assert [n for n in names if tools.is_read_only(n)] == ["read_file", "list_files", "search_files"]


# --- read_file -------------------------------------------------------------

def test_read_file_numbers_lines(tools):
    assert ok(tools.call("read_file", {"path": "pkg/app.py"})) == "1\tdef main():\n2\t    return 'Hello'"


def test_read_file_pages_with_offset_and_limit(tools, root):
    (root / "long.txt").write_text("".join(f"line {n}\n" for n in range(1, 11)))

    text = ok(tools.call("read_file", {"path": "long.txt", "offset": 3, "limit": 2}))

    assert text == "3\tline 3\n4\tline 4\n(long.txt has 10 lines; read more with offset=5)"


def test_read_file_caps_lines_per_call(tools, root):
    (root / "huge.txt").write_text("x\n" * (READ_LIMIT + 5))

    text = ok(tools.call("read_file", {"path": "huge.txt", "limit": READ_LIMIT + 5}))

    assert text.endswith(f"read more with offset={READ_LIMIT + 1})")


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        ({"path": "missing.py"}, "does not exist"),
        ({"path": "pkg"}, "is not a file"),
        ({"path": "image.bin"}, "not a UTF-8 text file"),
        ({"path": "README.md", "offset": 99}, "past the end"),
    ],
)
def test_read_file_errors(tools, arguments, message):
    assert message in err(tools.call("read_file", arguments))


def test_empty_file(tools, root):
    (root / "empty.txt").write_text("")

    assert ok(tools.call("read_file", {"path": "empty.txt"})) == "(empty.txt is empty)"


# --- staying inside the root -----------------------------------------------

def test_paths_outside_the_root_are_refused(tools):
    assert "outside the project root" in err(tools.call("read_file", {"path": "../secret.txt"}))


def test_absolute_paths_outside_the_root_are_refused(tools, root):
    outside = str(root.parent / "secret.txt")

    assert "outside the project root" in err(tools.call("read_file", {"path": outside}))
    assert "outside the project root" in err(tools.call("write_file", {"path": outside, "content": "x"}))
    assert (root.parent / "secret.txt").read_text() == "outside\n"


def test_symlinks_out_of_the_root_are_refused(tools, root):
    (root / "link.txt").symlink_to(root.parent / "secret.txt")

    assert "outside the project root" in err(tools.call("read_file", {"path": "link.txt"}))
    assert "link.txt" not in ok(tools.call("list_files", {}))
    assert ok(tools.call("search_files", {"pattern": "outside"})) == "no matches for 'outside'"


# --- list_files ------------------------------------------------------------

def test_list_files_defaults_to_everything_except_skipped_folders(tools):
    assert ok(tools.call("list_files", {})).splitlines() == [
        "README.md",
        "image.bin",
        "pkg/app.py",
        "pkg/util.py",
    ]


def test_double_star_glob_also_matches_top_level_files(tools, root):
    (root / "top.py").write_text("")

    assert ok(tools.call("list_files", {"pattern": "**/*.py"})).splitlines() == [
        "pkg/app.py",
        "pkg/util.py",
        "top.py",
    ]


def test_list_files_with_no_match(tools):
    assert ok(tools.call("list_files", {"pattern": "*.rs"})) == "no files match '*.rs'"


def test_list_files_is_capped(tools, root):
    (root / "many").mkdir()
    for n in range(LIST_LIMIT + 3):
        (root / "many" / f"{n:04}.txt").write_text("")

    text = ok(tools.call("list_files", {"pattern": "many/*"}))

    assert len(text.splitlines()) == LIST_LIMIT + 1
    assert text.endswith("(3 more not shown; narrow the pattern)")


# --- search_files ----------------------------------------------------------

def test_search_files_finds_lines_and_skips_git_and_binary_files(tools):
    assert ok(tools.call("search_files", {"pattern": "Hello"})).splitlines() == [
        "README.md:2: Hello world",
        "pkg/app.py:2:     return 'Hello'",
    ]


def test_search_files_glob(tools):
    assert ok(tools.call("search_files", {"pattern": "Hello", "glob": "**/*.py"})) == (
        "pkg/app.py:2:     return 'Hello'"
    )


def test_search_files_bad_regex_and_no_match(tools):
    assert "bad regular expression" in err(tools.call("search_files", {"pattern": "("}))
    assert ok(tools.call("search_files", {"pattern": "nope"})) == "no matches for 'nope'"


def test_search_files_is_capped(tools, root):
    (root / "many.txt").write_text("hit\n" * (SEARCH_LIMIT + 10))

    text = ok(tools.call("search_files", {"pattern": "hit"}))

    assert len(text.splitlines()) == SEARCH_LIMIT + 1
    assert "narrow the search" in text


# --- write_file ------------------------------------------------------------

def test_write_file_creates_folders(tools, root):
    assert ok(tools.call("write_file", {"path": "new/dir/a.txt", "content": "a\nb\n"})) == "Wrote new/dir/a.txt"
    assert (root / "new" / "dir" / "a.txt").read_text() == "a\nb\n"


def test_write_file_replaces(tools, root):
    ok(tools.call("write_file", {"path": "README.md", "content": "new"}))
    assert (root / "README.md").read_text() == "new"


# --- edit_file -------------------------------------------------------------

def test_edit_file_replaces_a_unique_match(tools, root):
    args = {"path": "pkg/app.py", "old_string": "'Hello'", "new_string": "'Bye'"}

    assert ok(tools.call("edit_file", args)) == "Edited pkg/app.py (1 replacement)"
    assert (root / "pkg" / "app.py").read_text() == "def main():\n    return 'Bye'\n"


def test_edit_file_refuses_an_ambiguous_match(tools, root):
    args = {"path": "pkg/util.py", "old_string": "= 1", "new_string": "= 2"}

    assert "occurs 2 times" in err(tools.call("edit_file", args))
    assert (root / "pkg" / "util.py").read_text() == "X = 1\nY = 1\n"


def test_edit_file_replace_all(tools, root):
    args = {"path": "pkg/util.py", "old_string": "= 1", "new_string": "= 2", "replace_all": True}

    assert ok(tools.call("edit_file", args)) == "Edited pkg/util.py (2 replacements)"
    assert (root / "pkg" / "util.py").read_text() == "X = 2\nY = 2\n"


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        ({"path": "nope.py", "old_string": "a", "new_string": "b"}, "use write_file"),
        ({"path": "pkg/app.py", "old_string": "", "new_string": "b"}, "must not be empty"),
        ({"path": "pkg/app.py", "old_string": "absent", "new_string": "b"}, "not found"),
    ],
)
def test_edit_file_errors(tools, arguments, message):
    assert message in err(tools.call("edit_file", arguments))


def test_unknown_tool_and_bad_arguments(tools):
    assert err(tools.call("delete_file", {"path": "x"})) == "unknown tool 'delete_file'"
    assert "bad arguments" in err(tools.call("read_file", {}))
    assert "bad arguments" in err(tools.call("read_file", "README.md"))


# --- protected paths -------------------------------------------------------


@pytest.fixture
def guarded(root, monkeypatch):
    """A project with secrets, a harness folder, git internals and dependency files."""
    (root / ".env").write_text("ANTHROPIC_API_KEY=sk-secret\n")
    (root / ".env.local").write_text("TOKEN=also-secret\n")
    (root / ".env.example").write_text("ANTHROPIC_API_KEY=sk-ant-...\n")
    (root / "pkg" / ".env").write_text("NESTED=secret\n")
    (root / "harness" / "skills" / "s").mkdir(parents=True)
    (root / "harness" / "agent.py").write_text("MODEL = 'x'\n")
    (root / "harness" / "skills" / "s" / "SKILL.md").write_text("---\nname: s\n---\nDo it.\n")
    (root / "pyproject.toml").write_text("[project]\n")
    (root / "uv.lock").write_text("lock\n")
    monkeypatch.setattr(harness.files, "HARNESS_DIR", root / "harness")
    return FileTools(root, protect=["docs/**", "*.cfg"])


@pytest.mark.parametrize("name", [".env", ".env.local", ".ENV", ".env.production", "pkg/.env"])
def test_secrets_are_recognised(name):
    assert is_secret(name)


@pytest.mark.parametrize("name", [".env.example", "env.py", ".envrc", "README.md"])
def test_non_secrets(name):
    assert not is_secret(name)


@pytest.mark.parametrize("path", [".env", ".env.local", "pkg/.env", "pkg/../.env", "./.env"])
def test_secrets_cannot_be_read(guarded, path):
    assert "secret files (.env) cannot be read or changed" in err(guarded.call("read_file", {"path": path}))


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        ("write_file", {"path": ".env", "content": "X=1\n"}),
        ("write_file", {"path": ".env.new", "content": "X=1\n"}),
        ("edit_file", {"path": ".env", "old_string": "sk-secret", "new_string": "x"}),
    ],
)
def test_secrets_cannot_be_written(guarded, root, name, arguments):
    assert "is protected" in err(guarded.call(name, arguments))
    assert (root / ".env").read_text() == "ANTHROPIC_API_KEY=sk-secret\n"
    assert not (root / ".env.new").exists()


def test_a_symlink_to_a_secret_cannot_be_read(guarded, root):
    (root / "notes.txt").symlink_to(root / ".env")

    assert "is protected" in err(guarded.call("read_file", {"path": "notes.txt"}))


def test_secrets_are_hidden_from_list_and_search(guarded, root):
    (root / "pointer.txt").symlink_to(root / ".env")

    listing = ok(guarded.call("list_files", {"pattern": "**/*"})).splitlines()
    found = ok(guarded.call("search_files", {"pattern": "secret|sk-"}))

    assert ".env.example" in listing
    assert not {".env", ".env.local", "pkg/.env", "pointer.txt"} & set(listing)
    assert "sk-secret" not in found
    assert "also-secret" not in found
    assert ".env.example:1:" in found  # the template is still searchable


def test_env_example_can_be_read_but_not_edited(guarded, root):
    assert "sk-ant-..." in ok(guarded.call("read_file", {"path": ".env.example"}))
    arguments = {"path": ".env.example", "old_string": "...", "new_string": "<key>"}

    assert "(dotted file or folder)" in err(guarded.call("edit_file", arguments))
    assert (root / ".env.example").read_text() == "ANTHROPIC_API_KEY=sk-ant-...\n"


@pytest.mark.parametrize(
    ("path", "reason"),
    [
        ("harness/agent.py", "the harness's own code, personas, skills and scripts"),
        ("harness/skills/s/SKILL.md", "the harness's own code, personas, skills and scripts"),
        ("harness/skills/s/scripts/run.py", "the harness's own code, personas, skills and scripts"),
        ("pkg/../harness/agent.py", "the harness's own code, personas, skills and scripts"),
        (".git/config", "dotted file or folder"),
        (".git/hooks/pre-commit", "dotted file or folder"),
        ("vendor/.git/config", "dotted file or folder"),
        (".gitignore", "dotted file or folder"),
        (".github/workflows/ci.yml", "dotted file or folder"),
        (".claude/settings.json", "dotted file or folder"),
        (".mcp.json", "dotted file or folder"),
        (".pre-commit-config.yaml", "dotted file or folder"),
        (".vscode/tasks.json", "dotted file or folder"),
        ("pkg/.hidden/notes.md", "dotted file or folder"),
        ("pkg/.npmrc", "dotted file or folder"),
        ("pyproject.toml", "dependency file"),
        ("uv.lock", "dependency file"),
        ("demo/pyproject.toml", "dependency file"),
        ("docs/guide.md", "matches --protect 'docs/**'"),
        ("setup.cfg", "matches --protect '*.cfg'"),
    ],
)
def test_write_protected_paths_cannot_be_written(guarded, root, path, reason):
    message = err(guarded.call("write_file", {"path": path, "content": "pwned\n"}))

    assert message == f"{path!r} is protected and cannot be changed by the agent ({reason})"
    assert not (root / "harness" / "skills" / "s" / "scripts").exists()  # nothing created
    assert not (root / "docs").exists()
    assert not (root / "demo").exists()
    assert not (root / "vendor").exists()
    assert not any((root / d).exists() for d in (".github", ".claude", ".vscode", "pkg/.hidden"))


def test_write_protected_paths_cannot_be_edited(guarded, root):
    arguments = {"path": "harness/agent.py", "old_string": "x", "new_string": "y"}

    assert "is protected" in err(guarded.call("edit_file", arguments))
    assert (root / "harness" / "agent.py").read_text() == "MODEL = 'x'\n"


def test_a_symlink_into_the_harness_cannot_be_written(guarded, root):
    (root / "pkg" / "agent_link.py").symlink_to(root / "harness" / "agent.py")

    assert "is protected" in err(guarded.call("write_file", {"path": "pkg/agent_link.py", "content": "x"}))
    assert (root / "harness" / "agent.py").read_text() == "MODEL = 'x'\n"


@pytest.mark.parametrize(
    "path", ["harness/agent.py", "harness/skills/s/SKILL.md", "pyproject.toml", ".git/config", ".gitignore"]
)
def test_write_protected_paths_can_still_be_read(guarded, root, path):
    (root / ".gitignore").write_text(".env\n")

    ok(guarded.call("read_file", {"path": path}))


def test_a_symlink_to_a_dotted_file_cannot_be_written(guarded, root):
    (root / ".gitignore").write_text(".env\n")
    (root / "ignore.txt").symlink_to(root / ".gitignore")

    assert "(dotted file or folder)" in err(guarded.call("write_file", {"path": "ignore.txt", "content": ""}))
    assert (root / ".gitignore").read_text() == ".env\n"


def test_a_root_inside_a_dotted_folder_is_still_writable(tmp_path):
    project = tmp_path / ".claude" / "worktrees" / "feature"  # e.g. a git worktree
    project.mkdir(parents=True)
    tools = FileTools(project)

    ok(tools.call("write_file", {"path": "app.py", "content": "X = 1\n"}))
    assert "(dotted file or folder)" in err(tools.call("write_file", {"path": ".gitignore", "content": ""}))


def test_unprotected_writes_still_work(guarded, root):
    ok(guarded.call("write_file", {"path": "pkg/new.py", "content": "Z = 3\n"}))

    assert (root / "pkg" / "new.py").read_text() == "Z = 3\n"


def test_the_real_harness_folder_is_protected():
    tools = FileTools(HARNESS_DIR.parent)  # e.g. qa_harness started in the repo root
    # Even if the guard failed, this edit could not change anything (old_string never matches).
    arguments = {"path": "harness/skills/jira-create-ticket/SKILL.md", "old_string": "\0never", "new_string": ""}

    assert "the harness's own code" in err(tools.call("edit_file", arguments))


def test_protected_summary_lists_built_ins_and_extras(guarded):
    assert guarded.protected_summary() == (
        ".env* (no read), .* (dotted), harness/, pyproject.toml, uv.lock, docs/**, *.cfg"
    )
