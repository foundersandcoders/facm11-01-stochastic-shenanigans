import logging

import pytest

from harness.skills import validate
from harness.skills.convention import (
    DEFAULT_MAX_WORDS,
    SKILLS_DIR,
    check,
    inspect_skill,
    max_words,
    parse,
)
from skill_helpers import make_skill


def errors_for(tmp_path, name="my-skill", **kwargs):
    return inspect_skill(make_skill(tmp_path, name, **kwargs)).errors


def test_a_valid_skill_has_no_problems(tmp_path):
    make_skill(tmp_path, "jira-task", assigned_roles="qa, dev")

    assert check(tmp_path) == []


# --- names -----------------------------------------------------------------

@pytest.mark.parametrize("name", ["jira-task", "prepare-test-strategy", "a", "step2", "x" * 50])
def test_valid_skill_names(tmp_path, name):
    assert errors_for(tmp_path, name) == []


@pytest.mark.parametrize(
    "name", ["Jira-Task", "jira_task", "jira--task", "-jira", "jira-", "jira task", "x" * 51]
)
def test_invalid_skill_names(tmp_path, name):
    errors = errors_for(tmp_path, name)

    assert len(errors) == 1 and "skill name" in errors[0]


# --- files and header ------------------------------------------------------

def test_md_file_must_have_the_folder_name(tmp_path):
    errors = errors_for(tmp_path, "jira-task", md_name="README")

    assert errors == ["jira-task.md not found (the file must have the folder's name)"]


def test_body_must_not_be_empty(tmp_path):
    assert errors_for(tmp_path, body="   ") == ["skill body is empty"]


def test_description_is_required(tmp_path):
    assert errors_for(tmp_path, description=None) == ["header needs a non-empty 'description'"]


def test_unknown_header_field_is_rejected(tmp_path):
    errors = errors_for(tmp_path, assigned_role="qa")  # typo for assigned_roles

    assert "unknown header field 'assigned_role'" in errors[0]


@pytest.mark.parametrize(
    "text, message",
    [
        ("no header\n", "must start with a '---' header line"),
        ("---\ndescription: x\nbody\n", "header is not closed with '---'"),
        ("---\njust words\n---\nbody\n", "header line is not 'key: value'"),
        ("---\ndescription: a\ndescription: b\n---\nbody\n", "appears twice"),
    ],
)
def test_malformed_headers(text, message):
    with pytest.raises(ValueError, match=message):
        parse(text)


def test_parse_splits_header_and_body():
    header, body = parse("---\ndescription: Hi: there\nassigned_roles:\n---\n\nLine 1\nLine 2\n")

    assert header == {"description": "Hi: there", "assigned_roles": ""}
    assert body == "Line 1\nLine 2"


# --- assigned_roles --------------------------------------------------------

@pytest.mark.parametrize(
    "value, roles",
    [(None, ()), ("", ()), ("qa", ("qa",)), ("qa, dev", ("qa", "dev")), ("qa, dev-lead", ("qa", "dev-lead"))],
)
def test_valid_assigned_roles(tmp_path, value, roles):
    found = inspect_skill(make_skill(tmp_path, "s", assigned_roles=value))

    assert found.errors == []
    assert found.assigned_roles == roles


@pytest.mark.parametrize("value", ["qa,dev", "qa ,dev", "qa,  dev", "qa, , dev", "qa,"])
def test_assigned_roles_must_use_comma_and_one_space(tmp_path, value):
    errors = errors_for(tmp_path, assigned_roles=value)

    assert len(errors) == 1 and "comma and one space" in errors[0]


@pytest.mark.parametrize("value", ["QA", "qa, Dev", "qa_lead"])
def test_role_names_follow_the_naming_rule(tmp_path, value):
    errors = errors_for(tmp_path, assigned_roles=value)

    assert len(errors) == 1 and "role" in errors[0]


# --- assigned_tools --------------------------------------------------------

def test_assigned_tools_are_kept_in_listed_order(tmp_path):
    folder = make_skill(
        tmp_path, "s", assigned_tools="second, first", tools={"first": "x = 1\n", "second": "y = 2\n"}
    )

    found = inspect_skill(folder)

    assert found.errors == [] and found.missing_tools == ()
    assert [name for name, _ in found.tools] == ["second", "first"]
    assert found.tools[0][1] == folder / "tools" / "second.py"


def test_tool_scripts_are_checked_but_never_executed(tmp_path):
    folder = make_skill(tmp_path, "s", assigned_tools="boom", tools={"boom": "raise SystemExit(9)\n"})

    assert inspect_skill(folder).missing_tools == ()  # compiles fine, and did not run


def test_missing_and_broken_tools_are_reported_not_fatal(tmp_path):
    folder = make_skill(tmp_path, "s", assigned_tools="gone, broken", tools={"broken": "def (:\n"})

    found = inspect_skill(folder)

    assert found.errors == []  # the skill itself is still loadable
    assert found.missing_tools == (
        ("gone", "tools/gone.py not found"),
        ("broken", "tools/broken.py has a syntax error on line 1"),
    )


def test_validator_counts_unavailable_tools_as_problems(tmp_path):
    make_skill(tmp_path, "s", assigned_tools="gone")

    assert check(tmp_path) == ["s: assigned tool 'gone' is not available (tools/gone.py not found)"]


def test_unlisted_tool_scripts_are_ignored(tmp_path):
    make_skill(tmp_path, "s", tools={"helper": "x = 1\n"})

    assert check(tmp_path) == []


@pytest.mark.parametrize("value", ["Check-Markers", "check-markers", "check_markers.py", "1tool"])
def test_tool_names_must_be_module_names(tmp_path, value):
    errors = errors_for(tmp_path, assigned_tools=value)

    assert len(errors) == 1 and "Python module name" in errors[0]


def test_assigned_tools_use_the_same_list_format(tmp_path):
    errors = errors_for(tmp_path, assigned_tools="a,b")

    assert len(errors) == 1 and "comma and one space" in errors[0]


# --- word limit ------------------------------------------------------------

def test_default_word_limit(tmp_path, monkeypatch):
    monkeypatch.delenv("SKILLS_MAX_WORDS_SIZE", raising=False)

    assert errors_for(tmp_path, "ok", body="word " * 1000) == []
    errors = errors_for(tmp_path, "too-long", body="word " * 1001)
    assert errors == ["body has 1001 words; the limit is 1000 (SKILLS_MAX_WORDS_SIZE)"]


def test_word_limit_excludes_the_header(tmp_path, monkeypatch):
    monkeypatch.setenv("SKILLS_MAX_WORDS_SIZE", "3")

    assert errors_for(tmp_path, description="many many many many words", body="one two three") == []


def test_word_limit_from_env(tmp_path, monkeypatch):
    monkeypatch.setenv("SKILLS_MAX_WORDS_SIZE", "5")

    assert max_words() == 5
    assert "the limit is 5" in errors_for(tmp_path, body="a b c d e f")[0]


@pytest.mark.parametrize("raw", ["abc", "0", "-1", "", "1.5"])
def test_invalid_word_limit_falls_back_with_a_warning(monkeypatch, caplog, raw):
    monkeypatch.setenv("SKILLS_MAX_WORDS_SIZE", raw)

    with caplog.at_level(logging.WARNING):
        assert max_words() == DEFAULT_MAX_WORDS
    assert "SKILLS_MAX_WORDS_SIZE" in caplog.text


# --- CLI -------------------------------------------------------------------

def test_cli_exits_0_when_valid(tmp_path, capsys):
    make_skill(tmp_path, "good")

    assert validate.main([str(tmp_path)]) == 0
    assert "OK: 1 skill(s) valid" in capsys.readouterr().out


def test_cli_prints_each_problem_and_exits_1(tmp_path, capsys):
    make_skill(tmp_path, "Bad_Name")
    make_skill(tmp_path, "no-desc", description=None)

    assert validate.main([str(tmp_path)]) == 1
    out = capsys.readouterr().out.splitlines()
    assert len(out) == 2
    assert out[0].startswith("Bad_Name: skill name")
    assert out[1] == "no-desc: header needs a non-empty 'description'"


def test_cli_rejects_a_missing_directory(tmp_path, capsys):
    assert validate.main([str(tmp_path / "nope")]) == 1
    assert "not a directory" in capsys.readouterr().err


def test_private_and_hidden_folders_are_not_skills(tmp_path):
    (tmp_path / "__pycache__").mkdir()
    (tmp_path / ".cache").mkdir()
    (tmp_path / "notes.txt").write_text("not a skill")

    assert check(tmp_path) == []


def test_the_repos_own_skills_are_valid(monkeypatch):
    monkeypatch.delenv("SKILLS_MAX_WORDS_SIZE", raising=False)

    assert check(SKILLS_DIR) == []
