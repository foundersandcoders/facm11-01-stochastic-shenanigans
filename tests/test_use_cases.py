import pytest

from harness import use_cases
from harness.approval import GatedTools
from harness.use_cases import USE_CASES, ScopedTools, UseCase


class FakeTools:
    READ_ONLY = {"jira__jira_get_issue", "jira__jira_search", "discord__read_messages"}
    NAMES = (
        "jira__jira_get_issue",
        "jira__jira_search",
        "jira__jira_add_comment",
        "jira__jira_update_issue",
        "jira__jira_transition_issue",
        "jira__jira_create_issue",
        "jira__jira_delete_issue",
        "discord__read_messages",
        "discord__send",
    )

    def __init__(self):
        self.calls = []

    def definitions(self):
        return [{"name": n, "description": "", "input_schema": {}} for n in self.NAMES]

    def is_read_only(self, name):
        return name in self.READ_ONLY

    def call(self, name, arguments):
        self.calls.append(name)
        return f"ran {name}", False


def names(provider):
    return [d["name"] for d in provider.definitions()]


def test_registry_has_the_two_spec_use_cases():
    assert list(USE_CASES) == ["qa", "dev"]


@pytest.mark.parametrize("name", list(USE_CASES))
def test_every_use_case_has_a_persona_prompt(name):
    prompt = USE_CASES[name].persona_prompt
    assert prompt.startswith(f"# You are the {USE_CASES[name].title}")


def test_ticket_is_added_to_the_system_prompt():
    qa = USE_CASES["qa"]
    assert qa.system_prompt() == qa.persona_prompt
    assert "The target ticket is `PROJ-7`." in qa.system_prompt("PROJ-7")


def test_get_names_the_choices_for_an_unknown_use_case():
    with pytest.raises(KeyError, match="qa, dev"):
        use_cases.get("ops")


@pytest.mark.parametrize("name", ["qa", "dev"])
def test_scope_exposes_jira_reads_and_write_back_only(name):
    scoped = ScopedTools(FakeTools(), USE_CASES[name])

    assert names(scoped) == [
        "jira__jira_get_issue",
        "jira__jira_search",
        "jira__jira_add_comment",
        "jira__jira_update_issue",
        "jira__jira_transition_issue",
    ]


def test_out_of_scope_calls_are_refused_without_running():
    tools = FakeTools()
    scoped = ScopedTools(tools, USE_CASES["qa"])

    text, is_error = scoped.call("jira__jira_delete_issue", {})

    assert is_error and "not available to the QA Refinement Agent" in text
    assert tools.calls == []


def test_write_tool_listed_as_read_pattern_is_still_hidden():
    uc = UseCase(name="x", title="X", summary="", tools=("*",), write_actions=())
    scoped = ScopedTools(FakeTools(), uc)

    assert names(scoped) == sorted(FakeTools.READ_ONLY, key=FakeTools.NAMES.index)


def test_provider_without_read_only_info_exposes_only_listed_writes():
    class Plain:
        def definitions(self):
            return [{"name": "jira__jira_get_issue"}, {"name": "jira__jira_add_comment"}]

        def call(self, name, arguments):
            return "ok", False

    assert names(ScopedTools(Plain(), USE_CASES["qa"])) == ["jira__jira_add_comment"]


def test_yolo_cannot_reach_tools_outside_the_scope():
    tools = FakeTools()
    gated = GatedTools(ScopedTools(tools, USE_CASES["dev"]), yolo=True)

    assert "jira__jira_create_issue" not in names(gated)
    _, is_error = gated.call("jira__jira_create_issue", {})
    assert is_error and tools.calls == []


def test_permitted_writes_still_need_approval():
    tools = FakeTools()
    gated = GatedTools(ScopedTools(tools, USE_CASES["qa"]), ask=None)

    _, is_error = gated.call("jira__jira_add_comment", {})
    assert is_error and tools.calls == []
    assert gated.call("jira__jira_get_issue", {}) == ("ran jira__jira_get_issue", False)
