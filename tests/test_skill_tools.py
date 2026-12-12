import pytest

from harness.skills import SkillTools, load
from skill_helpers import make_skill


@pytest.fixture
def templates(tmp_path):
    root = tmp_path / "templates"
    for variant in ("story", "bug"):
        (root / "tickets" / variant).mkdir(parents=True)
        (root / "tickets" / variant / "template.md").write_text(f"# [{variant}] template\n")
    (root / "notes").mkdir()
    (root / "notes" / "template.md").write_text("# Notes\n")
    return root


@pytest.fixture
def skills(tmp_path, templates):
    root = tmp_path / "skills"
    make_skill(root, "create-ticket", body="Ask for a name.", template="tickets")
    make_skill(root, "write-notes", body="Keep it short.", template="notes", assigned_roles="dev")
    make_skill(root, "plain", body="No template here.")
    return lambda persona: load(persona, root, templates_dir=templates)


def enum(tools, name):
    [definition] = [d for d in tools.definitions() if d["name"] == name]
    return definition["input_schema"]["properties"]["name"]["enum"]


# --- definitions -----------------------------------------------------------

def test_no_skills_means_no_tools():
    assert SkillTools([]).definitions() == []


def test_enums_hold_the_personas_skills_and_templates_sorted(skills):
    tools = SkillTools(skills("qa"))

    assert [d["name"] for d in tools.definitions()] == ["load_skill", "load_template"]
    assert enum(tools, "load_skill") == ["create-ticket", "plain"]
    assert enum(tools, "load_template") == ["tickets/bug", "tickets/story"]


def test_templates_of_other_personas_skills_are_not_offered(skills):
    assert "notes" not in enum(SkillTools(skills("qa")), "load_template")
    assert enum(SkillTools(skills("dev")), "load_template") == [
        "notes",
        "tickets/bug",
        "tickets/story",
    ]


def test_no_templates_means_no_load_template(tmp_path):
    make_skill(tmp_path, "plain")

    assert [d["name"] for d in SkillTools(load(None, tmp_path)).definitions()] == ["load_skill"]


def test_definitions_are_strict_and_stable(skills):
    first, second = SkillTools(skills("qa")).definitions(), SkillTools(skills("qa")).definitions()

    assert first == second
    for definition in first:
        assert definition["strict"] is True
        assert definition["input_schema"]["additionalProperties"] is False
        assert definition["input_schema"]["required"] == ["name"]


def test_both_tools_are_read_only(skills):
    tools = SkillTools(skills("qa"))

    assert tools.is_read_only("load_skill")
    assert tools.is_read_only("load_template")
    assert not tools.is_read_only("jira__create_issue")


# --- load_skill ------------------------------------------------------------

def test_load_skill_returns_the_body_and_its_templates(skills):
    text, is_error = SkillTools(skills("qa")).call("load_skill", {"name": "create-ticket"})

    assert not is_error
    assert text == (
        '<skill name="create-ticket">\nAsk for a name.\n</skill>\n'
        "Template: tickets. Load one with load_template: tickets/bug, tickets/story."
    )


def test_load_skill_without_template_has_no_template_line(skills):
    text, _ = SkillTools(skills("qa")).call("load_skill", {"name": "plain"})

    assert text == '<skill name="plain">\nNo template here.\n</skill>'


def test_repeat_load_skill_returns_the_description_not_the_body(skills):
    tools = SkillTools(skills("qa"))
    tools.call("load_skill", {"name": "create-ticket"})

    text, is_error = tools.call("load_skill", {"name": "create-ticket"})

    assert not is_error
    assert "already loaded" in text
    assert "Description: What create-ticket does" in text
    assert "Ask for a name." not in text


def test_each_agent_starts_with_nothing_loaded(skills):
    SkillTools(skills("qa")).call("load_skill", {"name": "plain"})

    text, _ = SkillTools(skills("qa")).call("load_skill", {"name": "plain"})

    assert "No template here." in text


@pytest.mark.parametrize("arguments", [{"name": "write-notes"}, {"name": "nope"}, {}, None])
def test_load_skill_rejects_skills_outside_the_persona(skills, arguments):
    text, is_error = SkillTools(skills("qa")).call("load_skill", arguments)

    assert is_error
    assert text.endswith("available: create-ticket, plain")


# --- load_template ---------------------------------------------------------

def test_load_template_returns_the_file(skills):
    text, is_error = SkillTools(skills("qa")).call("load_template", {"name": "tickets/story"})

    assert (text, is_error) == ("# [story] template\n", False)


def test_load_template_reads_the_file_on_each_call(skills, templates):
    tools = SkillTools(skills("qa"))
    (templates / "tickets" / "bug" / "template.md").write_text("# edited\n")

    assert tools.call("load_template", {"name": "tickets/bug"}) == ("# edited\n", False)


@pytest.mark.parametrize("name", ["notes", "tickets", "../secrets", "tickets/../../x"])
def test_load_template_rejects_names_not_offered(skills, name):
    text, is_error = SkillTools(skills("qa")).call("load_template", {"name": name})

    assert is_error
    assert text == f"unknown template {name!r}; available: tickets/bug, tickets/story"


def test_deleted_template_is_an_error(skills, templates):
    tools = SkillTools(skills("qa"))
    (templates / "tickets" / "bug" / "template.md").unlink()

    assert tools.call("load_template", {"name": "tickets/bug"}) == (
        "template 'tickets/bug' is no longer available",
        True,
    )


def test_unknown_tool_is_an_error(skills):
    assert SkillTools(skills("qa")).call("load_everything", {}) == (
        "unknown tool 'load_everything'",
        True,
    )
