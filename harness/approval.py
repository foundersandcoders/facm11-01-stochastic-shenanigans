"""Approval gate between the agent and its tools.

Read-only tools run freely. Anything else (creating, editing, transitioning,
deleting...) needs the user's say-so, an --allow pattern, or --yolo. --deny
patterns hide tools from the model entirely. Patterns are fnmatch globs over
the exposed tool name, e.g. "jira__*" or "*__jira_add_comment".

GatedTools wraps any provider with definitions()/call(), so the agent loop is
unchanged. The provider may also offer is_read_only(name), or
is_read_only_call(name, arguments) when it depends on the arguments (bash);
without either every tool counts as a write. It may offer refusal(name,
arguments) -> reason or None: a refused call is never asked about or run, even
with --allow or --yolo.
"""

from fnmatch import fnmatchcase

from harness import ui
from harness.describe import describe


class GatedTools:
    def __init__(self, tools, ask=None, allow=(), deny=(), yolo=False, before_call=None):
        """`ask(name, arguments) -> bool` prompts the user; None means nobody
        is there to ask (non-interactive), so unapproved writes are refused.
        `before_call()`, if given, runs before every call (run or refused)."""
        self._tools = tools
        self._ask = ask
        self._allow = list(allow)
        self._deny = list(deny)
        self._yolo = yolo
        self._before_call = before_call
        self.history = []  # one dict per call the model asked for

    def definitions(self):
        return [d for d in self._tools.definitions() if not self._denied(d["name"])]

    def call(self, name, arguments):
        if self._before_call:
            self._before_call()
        text, is_error, ran = self._call(name, arguments)
        self.history.append(
            {"name": name, "arguments": arguments, "ran": ran, "is_error": is_error}
        )
        return text, is_error

    def _call(self, name, arguments):
        if self._denied(name):
            return f"Tool {name} is disabled by --deny.", True, False
        refusal = getattr(self._tools, "refusal", None)
        if refusal and (reason := refusal(name, arguments)):
            return reason, True, False
        if not self._needs_approval(name, arguments):
            return (*self._tools.call(name, arguments), True)
        if self._ask is None:
            return (
                f"Not run: {name} can change data and was not approved. "
                f"Tell the user to rerun with --allow '{name}' (or --yolo) to permit it.",
                True,
                False,
            )
        if not self._ask(name, arguments):
            return f"The user declined to run {name}.", True, False
        return (*self._tools.call(name, arguments), True)

    def _needs_approval(self, name, arguments):
        if self._yolo or _matches(name, self._allow):
            return False
        per_call = getattr(self._tools, "is_read_only_call", None)
        if per_call:
            return not per_call(name, arguments)
        is_read_only = getattr(self._tools, "is_read_only", None)
        return not (is_read_only and is_read_only(name))

    def _denied(self, name):
        return _matches(name, self._deny)


def _matches(name, patterns):
    return any(fnmatchcase(name, p) for p in patterns)


def ask_in_terminal(name, arguments):
    """Describe the call in plain English (from its real arguments) and ask.
    Anything but yes declines; dangerous actions need `yes` typed in full."""
    with ui.paused():
        try:
            approved = ui.approve(describe(name, arguments), name, arguments)
        except (EOFError, KeyboardInterrupt):
            ui.blank()
            approved = False
        if not approved:
            ui.note("approval_declined", "Cancelled. Nothing was changed.")
        return approved
