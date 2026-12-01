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
