import pytest

from harness.approval import GatedTools
from harness.files import LIST_LIMIT, READ_LIMIT, SEARCH_LIMIT, FileTools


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


def test_writes_need_approval_through_the_gate(tools, root):
    gated = GatedTools(tools, ask=None)

    assert gated.call("read_file", {"path": "README.md"})[1] is False
    text, is_error = gated.call("write_file", {"path": "README.md", "content": "gone"})
    assert is_error and "not approved" in text
    assert (root / "README.md").read_text() == "# Demo\nHello world\n"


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
    "arguments, message",
    [
        ({"path": "missing.py"}, "does not exist"),
        ({"path": "pkg"}, "is not a file"),
        ({"path": "image.bin"}, "not a UTF-8 text file"),
        ({"path": "README.md", "offset": 99}, "past the end"),
        ({}, "bad arguments"),
    ],
)
def test_read_file_errors(tools, arguments, message):
    assert message in err(tools.call("read_file", arguments))


def test_empty_file(tools, root):
    (root / "empty.txt").write_text("")

    assert ok(tools.call("read_file", {"path": "empty.txt"})) == "(empty.txt is empty)"


# --- staying inside the root -----------------------------------------------

@pytest.mark.parametrize("path", ["../secret.txt", "pkg/../../secret.txt"])
def test_paths_outside_the_root_are_refused(tools, path):
    assert "outside the project root" in err(tools.call("read_file", {"path": path}))


def test_absolute_paths_outside_the_root_are_refused(tools, root):
    outside = str(root.parent / "secret.txt")

    assert "outside the project root" in err(tools.call("read_file", {"path": outside}))
    assert "outside the project root" in err(tools.call("write_file", {"path": outside, "content": "x"}))
    assert (root.parent / "secret.txt").read_text() == "outside\n"


def test_absolute_paths_inside_the_root_work(tools, root):
    assert ok(tools.call("read_file", {"path": str(root / "README.md")})).startswith("1\t# Demo")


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


def test_search_files_glob_and_ignore_case(tools):
    text = ok(tools.call("search_files", {"pattern": "hello", "glob": "**/*.py", "ignore_case": True}))

    assert text == "pkg/app.py:2:     return 'Hello'"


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
    assert ok(tools.call("write_file", {"path": "new/dir/a.txt", "content": "a\nb\n"})) == (
        "Created new/dir/a.txt (2 lines)"
    )
    assert (root / "new" / "dir" / "a.txt").read_text() == "a\nb\n"


def test_write_file_replaces(tools, root):
    assert ok(tools.call("write_file", {"path": "README.md", "content": "new"})) == "Replaced README.md (1 lines)"
    assert (root / "README.md").read_text() == "new"


def test_write_file_refuses_a_folder(tools):
    assert "is a folder" in err(tools.call("write_file", {"path": "pkg", "content": "x"}))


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
    "arguments, message",
    [
        ({"path": "nope.py", "old_string": "a", "new_string": "b"}, "use write_file"),
        ({"path": "pkg/app.py", "old_string": "", "new_string": "b"}, "must not be empty"),
        ({"path": "pkg/app.py", "old_string": "main", "new_string": "main"}, "are the same"),
        ({"path": "pkg/app.py", "old_string": "absent", "new_string": "b"}, "not found"),
    ],
)
def test_edit_file_errors(tools, arguments, message):
    assert message in err(tools.call("edit_file", arguments))


def test_unknown_tool_and_bad_arguments(tools):
    assert err(tools.call("delete_file", {"path": "x"})) == "unknown tool 'delete_file'"
    assert err(tools.call("read_file", "README.md")) == "arguments must be an object"
