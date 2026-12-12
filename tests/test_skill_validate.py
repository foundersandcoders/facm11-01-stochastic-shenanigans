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

    assert len(errors) == 1
    assert "skill name" in errors[0]


# --- SKILL.md and spec frontmatter (agentskills.io) ------------------------

def test_skill_md_is_required(tmp_path):
    assert errors_for(tmp_path, "jira-task", md_name="jira-task.md") == ["SKILL.md not found"]


def test_body_must_not_be_empty(tmp_path):
    assert errors_for(tmp_path, body="   ") == ["skill body is empty"]


def test_name_is_required(tmp_path):
    assert errors_for(tmp_path, name_field=None) == ["frontmatter needs a 'name' (the folder name)"]


def test_name_must_match_the_folder(tmp_path):
    errors = errors_for(tmp_path, "jira-task", name_field="jira-tasks")

    assert errors == ["name 'jira-tasks' must match the folder name 'jira-task'"]


def test_description_is_required(tmp_path):
    assert errors_for(tmp_path, description=None) == ["frontmatter needs a non-empty 'description'"]


def test_description_at_most_1024_characters(tmp_path):
    assert errors_for(tmp_path, "ok", description="d" * 1024) == []
    assert errors_for(tmp_path, "too-long", description="d" * 1025) == [
        "description is longer than 1024 characters"
    ]


def test_harness_fields_at_the_top_level_are_rejected(tmp_path):
    [error] = errors_for(tmp_path, extra=["assigned_roles: qa"])

    assert "unknown frontmatter field(s) 'assigned_roles'" in error
    assert "harness fields go under 'metadata'" in error


def test_spec_optional_fields_are_accepted(tmp_path):
    extra = [
        "license: Apache-2.0",
        "compatibility: Requires Python 3.10+ and uv",
        "allowed-tools: Bash(git:*) Read",
        "metadata:",
        "  author: founders-and-coders",
        '  version: "1.0"',
        "  assigned_roles: qa",
    ]
    found = inspect_skill(make_skill(tmp_path, "s", extra=extra))

    assert found.errors == []
    assert found.assigned_roles == ("qa",)


def test_compatibility_at_most_500_characters(tmp_path):
    errors = errors_for(tmp_path, extra=[f"compatibility: {'c' * 501}"])

    assert errors == ["'compatibility' must be 1-500 characters"]


def test_metadata_values_must_be_strings(tmp_path):
    errors = errors_for(tmp_path, extra=["metadata:", "  version: 1.0"])

    assert errors == ["metadata 'version' must be a string value (quote it, e.g. version: \"1.0\")"]


def test_metadata_must_be_a_mapping(tmp_path):
    errors = errors_for(tmp_path, extra=["metadata: qa"])

    assert errors == ["'metadata' must be a mapping of string keys to string values"]


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("no frontmatter\n", "must start with '---' YAML frontmatter"),
        ("---\ndescription: x\nbody\n", "frontmatter is not closed with '---'"),
        ("---\ndescription: a: b\n---\nbody\n", "frontmatter is not valid YAML"),
        ("---\n- a list\n---\nbody\n", "frontmatter must be a YAML mapping"),
    ],
)
def test_malformed_frontmatter(text, message):
    with pytest.raises(ValueError, match=message):
        parse(text)


def test_parse_splits_frontmatter_and_body():
    frontmatter, body = parse(
        '---\nname: s\ndescription: "Hi: there"\nmetadata:\n  assigned_roles:\n---\n\nLine 1\nLine 2\n'
    )

    assert frontmatter == {"name": "s", "description": "Hi: there", "metadata": {"assigned_roles": None}}
    assert body == "Line 1\nLine 2"


# --- assigned_roles --------------------------------------------------------

@pytest.mark.parametrize(
    ("value", "roles"),
    [(None, ()), ("", ()), ("qa", ("qa",)), ("qa, dev", ("qa", "dev")), ("qa, dev-lead", ("qa", "dev-lead"))],
)
def test_valid_assigned_roles(tmp_path, value, roles):
    found = inspect_skill(make_skill(tmp_path, "s", assigned_roles=value))

    assert found.errors == []
    assert found.assigned_roles == roles


@pytest.mark.parametrize("value", ["qa,dev", "qa ,dev", "qa,  dev", "qa, , dev", "qa,"])
def test_assigned_roles_must_use_comma_and_one_space(tmp_path, value):
    errors = errors_for(tmp_path, assigned_roles=value)

    assert len(errors) == 1
    assert "comma and one space" in errors[0]


@pytest.mark.parametrize("value", ["QA", "qa, Dev", "qa_lead"])
def test_role_names_follow_the_naming_rule(tmp_path, value):
    errors = errors_for(tmp_path, assigned_roles=value)

    assert len(errors) == 1
    assert "role" in errors[0]


# --- assigned_scripts --------------------------------------------------------

def test_assigned_scripts_are_kept_in_listed_order(tmp_path):
    folder = make_skill(
        tmp_path, "s", assigned_scripts="second, first", scripts={"first": "x = 1\n", "second": "y = 2\n"}
    )

    found = inspect_skill(folder)

    assert found.errors == []
    assert found.missing_scripts == ()
    assert [name for name, _ in found.scripts] == ["second", "first"]
    assert found.scripts[0][1] == folder / "scripts" / "second.py"


def test_scripts_are_checked_but_never_executed(tmp_path):
    folder = make_skill(tmp_path, "s", assigned_scripts="boom", scripts={"boom": "raise SystemExit(9)\n"})

    assert inspect_skill(folder).missing_scripts == ()  # compiles fine, and did not run


def test_missing_and_broken_scripts_are_reported_not_fatal(tmp_path):
    folder = make_skill(tmp_path, "s", assigned_scripts="gone, broken", scripts={"broken": "def (:\n"})

    found = inspect_skill(folder)

    assert found.errors == []  # the skill itself is still loadable
    assert found.missing_scripts == (
        ("gone", "scripts/gone.py not found"),
        ("broken", "scripts/broken.py has a syntax error on line 1"),
    )


def test_validator_counts_unavailable_scripts_as_problems(tmp_path):
    make_skill(tmp_path, "s", assigned_scripts="gone")

    assert check(tmp_path) == ["s: assigned script 'gone' is not available (scripts/gone.py not found)"]


def test_unlisted_scripts_are_ignored(tmp_path):
    make_skill(tmp_path, "s", scripts={"helper": "x = 1\n"})

    assert check(tmp_path) == []


@pytest.mark.parametrize("value", ["Check-Markers", "check-markers", "check_markers.py", "1tool"])
def test_script_names_must_be_module_names(tmp_path, value):
    errors = errors_for(tmp_path, assigned_scripts=value)

    assert len(errors) == 1
    assert "Python module name" in errors[0]


def test_assigned_scripts_use_the_same_list_format(tmp_path):
    errors = errors_for(tmp_path, assigned_scripts="a,b")

    assert len(errors) == 1
    assert "comma and one space" in errors[0]


# --- template --------------------------------------------------------------

@pytest.fixture
def templates(tmp_path):
    root = tmp_path / "templates"
    for variant in ("bug", "story"):
        (root / "tickets" / variant).mkdir(parents=True)
        (root / "tickets" / variant / "template.md").write_text("# t\n")
    (root / "release-notes").mkdir()
    (root / "release-notes" / "template.md").write_text("# r\n")
    (root / "empty" / "nothing-here").mkdir(parents=True)
    return root


def inspect_with(tmp_path, templates, **header):
    return inspect_skill(make_skill(tmp_path / "skills", "s", **header), templates_dir=templates)


@pytest.mark.parametrize("value", [None, ""])
def test_template_is_optional(tmp_path, templates, value):
    found = inspect_with(tmp_path, templates, template=value)

    assert found.errors == []
    assert found.template == ""
    assert found.templates == ()


def test_template_folder_variants_are_found_sorted(tmp_path, templates):
    found = inspect_with(tmp_path, templates, template="tickets")

    assert found.errors == []
    assert found.missing_template == ""
    assert [name for name, _ in found.templates] == ["tickets/bug", "tickets/story"]
    assert found.templates[0][1] == templates / "tickets" / "bug" / "template.md"


def test_template_md_directly_in_the_folder(tmp_path, templates):
    found = inspect_with(tmp_path, templates, template="release-notes")

    assert [name for name, _ in found.templates] == ["release-notes"]


@pytest.mark.parametrize("value", ["tickets, release-notes", "tickets,release-notes"])
def test_only_one_template_folder_is_allowed(tmp_path, templates, value):
    found = inspect_with(tmp_path, templates, template=value)

    assert found.errors == [f"template: {value!r} must name one template folder only"]


@pytest.mark.parametrize("value", ["Tickets", "tickets/bug", "../secrets", "my_templates"])
def test_template_name_follows_the_naming_rule(tmp_path, templates, value):
    errors = inspect_with(tmp_path, templates, template=value).errors

    assert len(errors) == 1
    assert errors[0].startswith("template: template ")


@pytest.mark.parametrize(
    ("value", "reason"),
    [
        ("docs", "docs/templates/docs/ not found"),
        ("empty", "docs/templates/empty/ has no template.md"),
    ],
)
def test_unavailable_template_is_reported_not_fatal(tmp_path, templates, value, reason):
    found = inspect_with(tmp_path, templates, template=value)

    assert found.errors == []  # the skill itself is still loadable
    assert found.missing_template == reason
    assert check(tmp_path / "skills", templates) == [
        f"s: template {value!r} is not available ({reason})"
    ]


def test_the_repos_ticket_templates_are_loadable(tmp_path):
    found = inspect_skill(make_skill(tmp_path, "s", template="tickets"))  # real docs/templates

    assert [name for name, _ in found.templates] == [
        "tickets/bug",
        "tickets/chore",
        "tickets/story",
        "tickets/task",
    ]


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
    assert out[1] == "no-desc: frontmatter needs a non-empty 'description'"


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
