import pytest

from harness.describe import describe, gerund, is_dangerous, label


def test_the_stos_9_example_reads_naturally():
    d = describe(
        "jira__jira_update_issue",
        {"issue_key": "STOS-9", "fields": '{"issuetype": {"name": "Bug"}}', "return_fields": "issuetype,summary"},
    )
    assert d.sentence == "Update STOS-9 in Jira"
    assert d.details == [("Issue type", "Bug")]  # JSON unpacked, wrapper collapsed, plumbing hidden
    assert d.progress == "Updating STOS-9 in Jira…"
    assert not d.dangerous


def test_template_arguments_are_not_repeated_as_details():
    d = describe("jira__jira_create_issue", {"project_key": "STOS", "issue_type": "Bug", "summary": "Login fails"})
    assert d.action == "Create a new Bug in STOS"
    assert d.details == [("Summary", "Login fails")]


def test_missing_template_argument_falls_back_to_generic_wording():
    d = describe("jira__jira_create_issue", {"summary": "x"})
    assert d.action == "Create issue"


def test_unknown_tools_still_read_reasonably():
    d = describe("jira__jira_link_issues", {"key": "A-1", "linkType": "blocks"})
    assert d.sentence == "Link issues A-1 in Jira"
    assert d.details == [("Link type", "blocks")]


def test_unknown_server_gets_a_title_cased_system_name():
    assert describe("google_drive__upload", {}).system == "Google Drive"


def test_local_tools_have_no_system():
    d = describe("write_file", {"path": "hello.txt", "content": "hi"})
    assert d.sentence == "Write hello.txt"
    assert d.details == [("Content", "hi")]


def test_long_values_are_cut():
    d = describe("write_file", {"path": "a.txt", "content": "\n".join(str(i) for i in range(20))})
    assert d.details[0][1].endswith("… (14 more lines)")


def test_lists_and_booleans_are_readable():
    d = describe("x__do", {"labels": ["ui", "cli"], "notify": False})
    assert d.details == [("Labels", "ui, cli"), ("Notify", "no")]


def test_bad_json_strings_are_shown_as_is():
    assert describe("x__do", {"fields": "{not json"}).details == [("Fields", "{not json")]


def test_non_dict_arguments_do_not_crash():
    assert describe("x__do", None).details == []


@pytest.mark.parametrize(
    ("name", "dangerous"),
    [
        ("jira__jira_delete_issue", True),
        ("discord__discord_delete_message", True),
        ("jira__jira_close_sprint", True),
        ("jira__jira_update_issue", False),
        ("write_file", False),
        ("jira__jira_get_closed_issues", False),  # "closed" isn't "close"
    ],
)
def test_dangerous_actions(name, dangerous):
    assert is_dangerous(name) is dangerous


@pytest.mark.parametrize(
    ("verb", "expected"),
    [("Update", "Updating"), ("Get", "Getting"), ("Read", "Reading"), ("See", "Seeing"), ("move", "moving")],
)
def test_gerund(verb, expected):
    assert gerund(verb) == expected


def test_labels():
    assert label("issue_type") == "Issue type"
    assert label("channelId") == "Channel"  # from approvals.yaml
    assert label("someCamelCase") == "Some camel case"
