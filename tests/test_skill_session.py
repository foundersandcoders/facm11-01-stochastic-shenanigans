import pytest

import harness.skills
from harness.skills import SkillSession
from skill_helpers import make_skill


class FakeAgent:
    def __init__(self):
        self.system = "untouched"
        self.messages = [{"role": "user", "content": "earlier turn"}]
        self.set_calls = 0

    def set_system(self, system):
        self.system = system
        self.set_calls += 1


@pytest.fixture
def root(tmp_path):
    make_skill(tmp_path, "shared")
    make_skill(tmp_path, "qa-only", assigned_roles="qa")
    make_skill(tmp_path, "dev-only", assigned_roles="dev")
    return tmp_path


def skill_names(system):
    return [b["text"].split('"')[1] for b in system[1:]] if system else []


def test_first_choice_sets_the_system_prompt(root):
    agent = FakeAgent()

    loaded = SkillSession(agent, root).choose("qa")

    assert [s.name for s in loaded] == ["qa-only", "shared"]
    assert skill_names(agent.system) == ["qa-only", "shared"]


def test_first_choice_of_no_persona_still_sets_the_system_prompt(root):
    agent = FakeAgent()

    SkillSession(agent, root).choose(None)

    assert agent.set_calls == 1
    assert skill_names(agent.system) == ["shared"]


def test_same_persona_again_is_a_no_op(root, monkeypatch):
    agent = FakeAgent()
    session = SkillSession(agent, root)
    first = session.choose("qa")
    loads = []
    monkeypatch.setattr(harness.skills, "load", lambda *a: loads.append(a))

    assert session.choose("qa") is first
    assert loads == []  # disk not re-read
    assert agent.set_calls == 1  # system prompt untouched


def test_changing_persona_replaces_skills_and_keeps_history(root):
    agent = FakeAgent()
    session = SkillSession(agent, root)
    session.choose("qa")
    history = list(agent.messages)

    session.choose("dev")

    assert skill_names(agent.system) == ["dev-only", "shared"]
    assert agent.messages == history
    assert session.persona == "dev"


def test_refresh_picks_up_edits_on_disk(root):
    agent = FakeAgent()
    session = SkillSession(agent, root)
    session.choose("qa")
    (root / "dev-only" / "dev-only.md").write_text(
        "---\ndescription: d\nassigned_roles: dev\n---\nEdited body\n"
    )

    session.choose("dev")

    assert "Edited body" in agent.system[1]["text"]


def test_persona_with_no_skills_clears_the_system_prompt(tmp_path):
    make_skill(tmp_path, "qa-only", assigned_roles="qa")
    agent = FakeAgent()
    session = SkillSession(agent, tmp_path)
    session.choose("qa")

    session.choose("dev")

    assert agent.system is None


def test_warns_the_user_about_unavailable_tools(tmp_path):
    make_skill(tmp_path, "jira-ticket", assigned_roles="qa", assigned_tools="check_markers")
    warnings = []

    SkillSession(FakeAgent(), tmp_path, warn=warnings.append).choose("qa")

    assert warnings == [
        "[skills] jira-ticket: tool 'check_markers' is not available "
        "(tools/check_markers.py not found); the skill will run without it"
    ]


def test_no_warning_for_skills_the_persona_does_not_use(tmp_path):
    make_skill(tmp_path, "dev-only", assigned_roles="dev", assigned_tools="gone")
    warnings = []

    SkillSession(FakeAgent(), tmp_path, warn=warnings.append).choose("qa")

    assert warnings == []


def test_default_warning_goes_to_stderr(tmp_path, capsys):
    make_skill(tmp_path, "s", assigned_tools="gone")

    SkillSession(FakeAgent(), tmp_path).choose(None)

    assert "tool 'gone' is not available" in capsys.readouterr().err
