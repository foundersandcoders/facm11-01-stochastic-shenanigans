import re
from pathlib import Path

TEMPLATES = Path(__file__).parent.parent / "docs" / "templates"


def test_every_ticket_template_in_the_readme_exists_under_tickets():
    readme = (TEMPLATES / "README.md").read_text()
    listed = re.findall(r"^\s+(\w+)/template\.md", readme, re.MULTILINE)

    assert sorted(listed) == ["bug", "chore", "story", "task"]
    for ticket_type in listed:
        assert (TEMPLATES / "tickets" / ticket_type / "template.md").is_file()


def test_no_ticket_templates_left_at_the_old_location():
    assert not list(TEMPLATES.glob("*/template.md"))


SECTION = r"<!-- qa-agent:begin {id} -->\n(.*?)<!-- qa-agent:end {id} -->"


def _section(text, section_id):
    match = re.search(SECTION.format(id=section_id), text, re.DOTALL)
    assert match, f"missing {section_id} markers"
    return match.group(1)


def test_every_template_numbers_criteria_and_edge_cases():
    """Spec open question 16: stable AC-n / EC-n ids in every ticket type."""
    for path in (TEMPLATES / "tickets").glob("*/template.md"):
        text = path.read_text()
        assert "- **AC-1** <criterion>" in _section(text, "acceptance-criteria"), path
        assert "- **EC-1** <edge case or risk>" in _section(text, "edge-cases"), path
        assert "AC-n, EC-n" in _section(text, "testing-strategy"), path


def test_readme_documents_the_stable_id_rules():
    readme = (TEMPLATES / "README.md").read_text()
    assert "## Stable IDs" in readme
    for prefix in ("AC-n", "EC-n", "Q-n"):
        assert prefix in readme
    assert "never reused or renumbered" in readme
