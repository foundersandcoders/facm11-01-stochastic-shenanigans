import logging

import pytest

from harness.skills import load, render_system
from skill_helpers import make_skill


def names(skills):
    return [s.name for s in skills]


@pytest.fixture
def root(tmp_path):
    make_skill(tmp_path, "shared")  # no assigned_roles: every persona
    make_skill(tmp_path, "empty-roles", assigned_roles="")  # empty: every persona
    make_skill(tmp_path, "qa-only", assigned_roles="qa")
    make_skill(tmp_path, "qa-and-dev", assigned_roles="qa, dev")
    return tmp_path


# --- persona matching ------------------------------------------------------

def test_qa_gets_shared_and_qa_skills_sorted_by_name(root):
    assert names(load("qa", root)) == ["empty-roles", "qa-and-dev", "qa-only", "shared"]


def test_dev_gets_shared_and_dev_skills(root):
    assert names(load("dev", root)) == ["empty-roles", "qa-and-dev", "shared"]


@pytest.mark.parametrize("persona", ["ops", "Qa", "QA", "q", "qa "])
def test_matching_is_exact(root, persona):
    assert names(load(persona, root)) == ["empty-roles", "shared"]


def test_no_persona_gets_only_skills_open_to_everyone(root):
    assert names(load(None, root)) == ["empty-roles", "shared"]


def test_is_for(root):
    skill = {s.name: s for s in load("qa", root)}["qa-and-dev"]

    assert skill.is_for("qa") and skill.is_for("dev")
    assert not skill.is_for("ops") and not skill.is_for(None)


# --- loading ---------------------------------------------------------------

def test_loads_the_skill_contents(tmp_path):
    folder = make_skill(tmp_path, "s", description="Does S", body="Step one.\nStep two.")

    [skill] = load(None, tmp_path)

    assert skill.description == "Does S"
    assert skill.body == "Step one.\nStep two."
    assert skill.path == folder


def test_invalid_skills_are_skipped_with_a_warning(tmp_path, caplog):
    make_skill(tmp_path, "good")
    make_skill(tmp_path, "Bad_Name")
    make_skill(tmp_path, "bad-roles", assigned_roles="qa,dev")

    with caplog.at_level(logging.WARNING):
        assert names(load(None, tmp_path)) == ["good"]
    assert "skipping skill Bad_Name" in caplog.text
    assert "skipping skill bad-roles" in caplog.text


def test_unavailable_tools_do_not_skip_the_skill(tmp_path):
    folder = make_skill(tmp_path, "s", assigned_tools="ok, gone", tools={"ok": "x = 1\n"})

    [skill] = load(None, tmp_path)

    assert skill.tools == (folder / "tools" / "ok.py",)
    assert skill.missing_tools == (("gone", "tools/gone.py not found"),)


def test_warns_the_user_about_unavailable_tools(tmp_path):
    make_skill(tmp_path, "jira-ticket", assigned_roles="qa", assigned_tools="check_markers")
    warnings = []

    load("qa", tmp_path, warn=warnings.append)

    assert warnings == [
        "[skills] jira-ticket: tool 'check_markers' is not available "
        "(tools/check_markers.py not found); the skill will run without it"
    ]


def test_no_warning_for_skills_the_persona_does_not_use(tmp_path):
    make_skill(tmp_path, "dev-only", assigned_roles="dev", assigned_tools="gone")
    warnings = []

    load("qa", tmp_path, warn=warnings.append)

    assert warnings == []


def test_default_warning_goes_to_stderr(tmp_path, capsys):
    make_skill(tmp_path, "s", assigned_tools="gone")

    load(None, tmp_path)

    assert "tool 'gone' is not available" in capsys.readouterr().err


def test_over_the_word_limit_is_skipped(tmp_path, monkeypatch):
    monkeypatch.setenv("SKILLS_MAX_WORDS_SIZE", "2")
    make_skill(tmp_path, "short", body="two words")
    make_skill(tmp_path, "long", body="three words here")

    assert names(load(None, tmp_path)) == ["short"]


def test_missing_skills_dir_loads_nothing(tmp_path):
    assert load("qa", tmp_path / "nope") == []


def test_loads_from_disk_every_time(tmp_path):
    folder = make_skill(tmp_path, "s", body="old")
    assert load(None, tmp_path)[0].body == "old"

    (folder / "s.md").write_text("---\ndescription: d\n---\nnew\n")

    assert load(None, tmp_path)[0].body == "new"


# --- rendering -------------------------------------------------------------

def test_no_skills_renders_no_system_prompt():
    assert render_system([]) is None


def test_renders_one_block_per_skill_after_an_intro(root):
    blocks = render_system(load("dev", root))

    assert len(blocks) == 4
    assert "skills are loaded" in blocks[0]["text"]
    assert blocks[1]["text"].startswith('<skill name="empty-roles">\nWhat empty-roles does\n\n')
    assert blocks[3]["text"].endswith("Do the thing.\n</skill>")


def test_cache_breakpoint_only_on_the_last_block(root):
    blocks = render_system(load("qa", root))

    assert blocks[-1]["cache_control"] == {"type": "ephemeral"}
    assert all("cache_control" not in b for b in blocks[:-1])


def test_rendering_is_byte_identical_across_loads(root):
    assert render_system(load("qa", root)) == render_system(load("qa", root))
