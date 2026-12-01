"""Skills: task instructions loaded into the agent's system prompt for a persona.

Each sub-folder of this package is one skill (see convention.py for the rules).
Nothing needs registering: drop a folder in, run `python -m harness.skills.validate`.

    skills = load("qa")            # re-reads disk; qa skills + skills open to everyone
    blocks = render_system(skills)  # system prompt blocks (None if no skills)

The CLI builds a fresh agent for each persona (STOS-6 `/use`), loading skills at
that point, so a persona change always gets that persona's current skills.
How skills are placed in the prompt (and why) is in docs/context-engineering.md.
"""

import logging
import sys
from dataclasses import dataclass
from pathlib import Path

from harness.skills.convention import SKILLS_DIR, inspect_skill, max_words, skill_dirs

log = logging.getLogger(__name__)

__all__ = ["SKILLS_DIR", "Skill", "load", "render_system"]

INTRO = (
    "The following skills are loaded for this session. When a task matches a "
    "skill's description, follow that skill's instructions."
)


@dataclass(frozen=True)
class Skill:
    name: str
    description: str
    assigned_roles: tuple  # empty = every persona
    tools: tuple  # paths of available tool scripts, in assigned order
    missing_tools: tuple  # (name, reason) of assigned tools that are unavailable
    body: str
    path: Path

    def is_for(self, persona):
        return not self.assigned_roles or persona in self.assigned_roles


def _warn_user(message):
    print(message, file=sys.stderr)


def load(persona, root=SKILLS_DIR, warn=_warn_user):
    """Read skills from disk; return the valid ones for persona, sorted by name.

    persona=None (no persona chosen) gets only skills open to every persona.
    Invalid skills are skipped with a logged warning. A loaded skill whose tools
    are unavailable still loads, with them in `missing_tools`, and the user is
    warned through `warn`.
    """
    limit = max_words()
    skills = []
    for folder in skill_dirs(root):
        found = inspect_skill(folder, limit)
        if found.errors:
            log.warning("skipping skill %s: %s", found.name, "; ".join(found.errors))
            continue
        skill = Skill(
            name=found.name,
            description=found.description,
            assigned_roles=found.assigned_roles,
            tools=tuple(path for _, path in found.tools),
            missing_tools=found.missing_tools,
            body=found.body,
            path=folder,
        )
        if not skill.is_for(persona):
            continue
        for name, reason in skill.missing_tools:
            warn(
                f"[skills] {skill.name}: tool '{name}' is not available ({reason}); "
                "the skill will run without it"
            )
        skills.append(skill)
    return skills


def render_system(skills):
    """System prompt blocks for these skills, or None if there are none.

    One block per skill, in the given (sorted) order, with the cache breakpoint on
    the last one. Output depends only on the skills, so it is byte-identical
    across calls and the prefix stays cached.
    """
    if not skills:
        return None
    blocks = [{"type": "text", "text": INTRO}]
    for skill in skills:
        text = f'<skill name="{skill.name}">\n{skill.description}\n\n{skill.body}\n</skill>'
        blocks.append({"type": "text", "text": text})
    blocks[-1]["cache_control"] = {"type": "ephemeral"}
    return blocks
