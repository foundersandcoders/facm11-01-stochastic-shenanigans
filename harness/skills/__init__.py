"""Skills: task instructions the agent loads on demand, per persona.

Each sub-folder of this package is one skill in the Agent Skills format: a folder
with SKILL.md and optional scripts/ (see convention.py for the rules).
Nothing needs registering: drop a folder in, run `python -m harness.skills.validate`.

    skills = load("qa")          # re-reads disk; qa skills + skills open to everyone
    index = render_index(skills)  # system prompt block: names and descriptions only
    tools = SkillTools(skills)    # load_skill / load_template / load_reference for the agent

The system prompt carries only the index; the agent calls load_skill for a
skill's instructions, load_template for a template it names and load_reference
for a reference document it names (docs/reference/). The CLI builds a
fresh agent for each persona (STOS-6 `/use`), loading skills at that point.
Design: docs/specs/skill-and-template-tools.md and docs/context-engineering.md.
"""

import logging
import sys
from dataclasses import dataclass
from pathlib import Path

from harness.adapters.references import REFERENCES_DIR
from harness.skills.convention import (
    SKILLS_DIR,
    TEMPLATES_DIR,
    inspect_skill,
    max_words,
    skill_dirs,
)
from harness.skills.tools import SkillTools

log = logging.getLogger(__name__)

__all__ = ["SKILLS_DIR", "TEMPLATES_DIR", "Skill", "SkillTools", "load", "render_index"]

INDEX_INTRO = (
    "## Skills\n\n"
    "Skills are instructions for specific tasks. Before starting a task that matches "
    "a skill below, call load_skill with its name and follow what it returns. If no "
    "skill fits, carry on without one."
)


@dataclass(frozen=True)
class Skill:
    name: str
    description: str
    assigned_roles: tuple  # empty = every persona
    scripts: tuple  # paths of available scripts (scripts/<name>.py), in assigned order
    missing_scripts: tuple  # (name, reason) of assigned scripts that are unavailable
    body: str
    path: Path
    template: str = ""  # template folder under docs/templates ("" = none or unavailable)
    templates: tuple = ()  # (name, path) of loadable templates, e.g. ("tickets/bug", ...)
    references: tuple = ()  # reference names it declares, e.g. ("gherkin/rule", ...)

    def is_for(self, persona):
        return not self.assigned_roles or persona in self.assigned_roles


def _warn_user(message):
    print(message, file=sys.stderr)


def load(
    persona,
    root=SKILLS_DIR,
    warn=_warn_user,
    templates_dir=TEMPLATES_DIR,
    references_dir=REFERENCES_DIR,
):
    """Read skills from disk; return the valid ones for persona, sorted by name.

    persona=None gets only skills open to every persona. Invalid skills are
    skipped with a logged warning. A skill whose scripts or template are
    unavailable (or references missing) still loads without them, and the user is
    warned through `warn`.
    """
    limit = max_words()
    skills = []
    for folder in skill_dirs(root):
        found = inspect_skill(folder, limit, templates_dir, references_dir)
        if found.errors:
            log.warning("skipping skill %s: %s", found.name, "; ".join(found.errors))
            continue
        skill = Skill(
            name=found.name,
            description=found.description,
            assigned_roles=found.assigned_roles,
            scripts=tuple(path for _, path in found.scripts),
            missing_scripts=found.missing_scripts,
            body=found.body,
            path=folder,
            template="" if found.missing_template else found.template,
            templates=found.templates,
            references=found.references,
        )
        if not skill.is_for(persona):
            continue
        for name, reason in skill.missing_scripts:
            warn(
                f"[skills] {skill.name}: script '{name}' is not available ({reason}); "
                "the skill will run without it"
            )
        if found.missing_template:
            warn(
                f"[skills] {skill.name}: template '{found.template}' is not available "
                f"({found.missing_template}); the skill will run without it"
            )
        for ref_id in found.missing_references:
            warn(
                f"[skills] {skill.name}: reference '{ref_id}' is not available "
                "(not found under docs/reference/); the skill will run without it"
            )
        skills.append(skill)
    return skills


def render_index(skills):
    """The skills index for the system prompt (one block), or None if no skills.

    Names and descriptions only, in the given (sorted) order. Output depends only
    on the skills, so it is byte-identical across calls and stays cached.
    """
    if not skills:
        return None
    lines = [f"- {s.name}: {s.description}" for s in skills]
    return [{"type": "text", "text": INDEX_INTRO + "\n\n" + "\n".join(lines)}]
