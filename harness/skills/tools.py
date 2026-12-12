"""The agent's skill tools: load_skill, load_template and load_reference.

A tool provider (definitions() / call() / is_read_only()) built from the skills
loaded for one agent, so the tools only offer that persona's skills, their
templates and their reference documents. All are read-only, so the approval gate
runs them without asking. See docs/specs/skill-and-template-tools.md.
"""

from harness.adapters.references import LocalReferences

LOAD_SKILL = "load_skill"
LOAD_TEMPLATE = "load_template"
LOAD_REFERENCE = "load_reference"

SKILL_DESCRIPTION = (
    "Load the full instructions of one of the skills listed in the system prompt. "
    "Call it before starting a task that matches a skill's description, then follow "
    "the instructions it returns. Skip it when no skill fits the task."
)
TEMPLATE_DESCRIPTION = (
    "Load a document template named by a skill you have loaded. Returns the template "
    "as markdown; follow its structure and markers."
)
REFERENCE_DESCRIPTION = (
    "Load one reference document (a technique, checklist or data list) named by a "
    "skill you have loaded. Load only the ones the task needs."
)


def _definition(name, description, choices, hint):
    return {
        "name": name,
        "description": description,
        "input_schema": {
            "type": "object",
            "properties": {"name": {"type": "string", "enum": choices, "description": hint}},
            "required": ["name"],
            "additionalProperties": False,
        },
        "strict": True,
    }


class SkillTools:
    """load_skill / load_template over one agent's skills.

    Remembers which skills it has returned in full, so a repeat load_skill gets
    the description and a short note instead of the body. One instance per agent
    (= per conversation). Note: if a turn fails and the agent rolls its history
    back, a skill loaded in that turn still counts as loaded.
    """

    def __init__(self, skills, references=None):
        self._skills = {s.name: s for s in skills}
        self._templates = {}  # template name -> path, across the persona's skills
        self._references = {}  # reference name -> names of the skills that declare it
        for skill in skills:
            self._templates.update(dict(skill.templates))
            for reference in skill.references:
                self._references.setdefault(reference, []).append(skill.name)
        self._source = references or LocalReferences()  # a ReferenceSource
        self._loaded = set()

    def definitions(self):
        if not self._skills:
            return []
        definitions = [
            _definition(
                LOAD_SKILL, SKILL_DESCRIPTION, sorted(self._skills), "Skill name from the skills list"
            )
        ]
        if self._templates:
            definitions.append(
                _definition(
                    LOAD_TEMPLATE,
                    TEMPLATE_DESCRIPTION,
                    sorted(self._templates),
                    "Template name, e.g. tickets/story",
                )
            )
        if self._references:
            definitions.append(
                _definition(
                    LOAD_REFERENCE,
                    REFERENCE_DESCRIPTION,
                    sorted(self._references),
                    "Reference name, e.g. gherkin/rule",
                )
            )
        return definitions

    def is_read_only(self, name):
        return name in (LOAD_SKILL, LOAD_TEMPLATE, LOAD_REFERENCE)

    def call(self, name, arguments):
        """Returns (text, is_error). Never raises for bad input."""
        requested = arguments.get("name") if isinstance(arguments, dict) else None
        if name == LOAD_SKILL:
            return self._load_skill(requested)
        if name == LOAD_TEMPLATE:
            return self._load_template(requested)
        if name == LOAD_REFERENCE:
            return self._load_reference(requested)
        return f"unknown tool {name!r}", True

    def _load_skill(self, name):
        skill = self._skills.get(name)
        if skill is None:
            return f"unknown skill {name!r}; available: {', '.join(sorted(self._skills))}", True
        if name in self._loaded:
            return (
                f"Skill '{name}' is already loaded earlier in this conversation; "
                f"follow those instructions.\nDescription: {skill.description}",
                False,
            )
        self._loaded.add(name)
        text = f'<skill name="{name}">\n{skill.body}\n</skill>'
        if skill.templates:
            names = ", ".join(template for template, _ in skill.templates)
            text += f"\nTemplate: {skill.template}. Load one with load_template: {names}."
        if skill.references:
            text += f"\nReferences (load with load_reference): {', '.join(skill.references)}."
        return text, False

    def _load_template(self, name):
        path = self._templates.get(name)
        if path is None:
            available = ", ".join(sorted(self._templates)) or "none"
            return f"unknown template {name!r}; available: {available}", True
        try:
            return path.read_text(encoding="utf-8"), False
        except (OSError, UnicodeDecodeError):
            return f"template {name!r} is no longer available", True

    def _load_reference(self, name):
        """Only references of a skill already loaded with load_skill (the tool's
        enum is fixed for the session so the prompt prefix stays cached)."""
        owners = self._references.get(name)
        if owners is None:
            available = ", ".join(sorted(self._references)) or "none"
            return f"unknown reference {name!r}; available: {available}", True
        if not self._loaded.intersection(owners):
            return f"load the skill first (load_skill: {' or '.join(owners)}), then the reference", True
        try:
            return f'<reference name="{name}">\n{self._source.read(name)}\n</reference>', False
        except (KeyError, OSError):
            return f"reference {name!r} is no longer available", True
