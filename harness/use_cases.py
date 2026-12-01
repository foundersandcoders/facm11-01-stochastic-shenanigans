"""Use-case registry: one entry per agent persona (spec §4.2).

A use case fixes, for the whole session, the persona prompt the model gets and
the tools it can see. Switching persona means starting a new session, so one
persona's write access never leaks into another's conversation.

Tool scoping is by fnmatch glob over the exposed tool name (`<server>__<tool>`):
  - `tools`: what the use case may see. Read-only matches run freely.
  - `write_actions`: the subset of `tools` that may change data. Writes outside
    this list are hidden from the model. Writes inside it still go through the
    approval gate (harness/approval.py).

Persona prompts live in harness/prompts/<name>.md so they are easy to edit.
"""

from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path

PROMPTS_DIR = Path(__file__).parent / "prompts"


@dataclass(frozen=True)
class UseCase:
    name: str
    title: str
    summary: str
    tools: tuple[str, ...]
    write_actions: tuple[str, ...]

    @property
    def persona_prompt(self):
        return (PROMPTS_DIR / f"{self.name}.md").read_text(encoding="utf-8")

    def system_prompt(self, ticket=None):
        if not ticket:
            return self.persona_prompt
        return (
            f"{self.persona_prompt}\n\n## This session\n\n"
            f"The target ticket is `{ticket}`. Work on this ticket only."
        )


# The Jira write tools both personas need: marked sections, comment, status.
_JIRA_WRITE_BACK = (
    "jira__jira_update_issue",
    "jira__jira_add_comment",
    "jira__jira_edit_comment",
    "jira__jira_transition_issue",
)

USE_CASES = {
    uc.name: uc
    for uc in (
        UseCase(
            name="qa",
            title="QA Refinement Agent",
            summary="refine a ticket: acceptance criteria, edge cases, testing strategy (spec §5)",
            tools=("jira__*",),
            write_actions=_JIRA_WRITE_BACK,
        ),
        UseCase(
            name="dev",
            title="Developer Agent",
            summary="plan and write tests for a refined ticket, then review local changes (spec §9)",
            tools=("jira__*",),
            write_actions=_JIRA_WRITE_BACK,
        ),
    )
}


def get(name):
    """Return the use case called `name`, or raise KeyError with the choices."""
    try:
        return USE_CASES[name]
    except KeyError:
        raise KeyError(f"unknown use case {name!r}; choose from: {', '.join(USE_CASES)}") from None


class ScopedTools:
    """Tool provider that only exposes what a use case permits.

    Wraps any provider with definitions()/call() (and optionally is_read_only),
    and offers the same interface, so GatedTools and the agent loop are unchanged.
    """

    def __init__(self, tools, use_case):
        self._tools = tools
        self._use_case = use_case

    def definitions(self):
        return [d for d in self._tools.definitions() if self.permits(d["name"])]

    def is_read_only(self, name):
        is_read_only = getattr(self._tools, "is_read_only", None)
        return bool(is_read_only and is_read_only(name))

    def permits(self, name):
        if not _matches(name, self._use_case.tools):
            return False
        return self.is_read_only(name) or _matches(name, self._use_case.write_actions)

    def call(self, name, arguments):
        if not self.permits(name):
            return f"Tool {name} is not available to the {self._use_case.title}.", True
        return self._tools.call(name, arguments)


def _matches(name, patterns):
    return any(fnmatchcase(name, p) for p in patterns)
