"""Questions in boxes: tool approvals, leaving with a conversation, missing settings."""

import json

from rich.console import Group
from rich.syntax import Syntax
from rich.table import Table
from rich.text import Text

from harness.ui import ask, state
from harness.ui.components import box, status


def approve(description, name, arguments):
    """Ask whether to run a tool call. True only for an explicit yes (for a
    dangerous action: `yes` typed in full). Raises EOFError / KeyboardInterrupt."""
    if state.is_plain():
        status.status("approve", description.sentence + (" (cannot be undone)" if description.dangerous else ""))
        state.screen.console.print(json.dumps(arguments, indent=2, ensure_ascii=False), markup=False, soft_wrap=True)
        question = "Type 'yes' to run this tool: " if description.dangerous else "Run this tool? [y/N] "
        return _accepted(input(question), description.dangerous)

    state.screen.console.print()
    state.screen.console.print(_approval_box(description))
    key = "approval_danger_prompt" if description.dangerous else "approval_prompt"
    question = state._text(key, "Type yes to confirm: " if description.dangerous else "Allow this? ")
    while True:
        answer = ask.styled_input(Text(question, style="approval.prompt"), history=False).strip().lower()
        if answer in {"d", "details"}:
            _show_details(name, arguments)
            continue
        return _accepted(answer, description.dangerous)


def show_env_problems(report):
    """The settings check failed: list the missing variables in a red box and
    say to add them to .env (based on .env.example). Stays on screen after
    leaving, so it can be read while editing .env."""
    names = Table.grid(padding=(0, 2))
    for name in report.missing_names:
        names.add_row(Text("•", style="approval.label"), Text(name, style="approval.action"))
    steps = state._text(
        "env_steps", "Add them to your .env file (see .env.example), then press {key} and type qa_harness to start again.",
    ).replace("{key}", ask.exit_key())
    state.screen.console.print()
    state.screen.console.print(box.Boxed(
        Group(
            Text(state._text("env_intro", "These environment variables are missing:"), style="approval.value"),
            Text(""), names, Text(""),
            Text(steps, style="approval.hint"),
        ),
        state._text("env_title", "Settings needed"),
        border="approval.danger.border", label="box.label.danger", tab="box.tab.danger",
    ))


def confirm_exit():
    """Ask before leaving, because the conversation history will be lost.
    True to leave: y/yes, or Ctrl-D again. Ctrl-C or anything else stays."""
    yes = {"y", "yes"}
    if state.is_plain():
        try:
            return input("Exit and lose this conversation's history? [y/N] ").strip().lower() in yes
        except EOFError:
            return True
        except KeyboardInterrupt:
            status.blank()
            return False
    state.screen.console.print()
    state.screen.console.print(box.Boxed(
        Group(
            Text(state._text("exit_warning", "Your conversation history will be lost."), style="approval.action"),
            Text(""),
            Text(state._text("exit_hint", "Type y to confirm, or n to cancel."), style="approval.hint"),
        ),
        state._text("exit_title", "Leave QA Harness?"),
        border="approval.danger.border", label="box.label.danger", tab="box.tab.danger",
    ))
    try:
        answer = ask.styled_input(Text(state._text("exit_prompt", "Exit? "), style="approval.prompt"), history=False)
    except EOFError:
        return True
    except KeyboardInterrupt:
        status.blank()
        return False
    return answer.strip().lower() in yes


def _accepted(answer, dangerous):
    answer = answer.strip().lower()
    return answer == "yes" if dangerous else answer in {"y", "yes"}


def _approval_box(description):
    prefix = "approval.danger" if description.dangerous else "approval"
    parts = [Text(description.action, style="approval.action")]
    if description.details:
        table = Table.grid(padding=(0, 3))
        for label, value in description.details:
            table.add_row(Text(label, style="approval.label"), Text(value, style="approval.value"))
        parts += [Text(""), table]
    hint = state._text(
        "approval_danger_hint" if description.dangerous else "approval_hint",
        "yes to confirm · anything else cancels · d details" if description.dangerous else "y yes · n no · d details",
    )
    parts += [Text(""), Text(hint, style="approval.hint")]  # inside, so never cut off
    return box.Boxed(
        Group(*parts),
        description.system or state._text("approval_title", "Approval needed"),
        border=f"{prefix}.border",
        label="box.label.danger" if description.dangerous else "box.label",
        tab="box.tab.danger" if description.dangerous else "box.tab",
    )


def _show_details(name, arguments):
    body = json.dumps(arguments, indent=2, ensure_ascii=False)
    state.screen.console.print(
        box.Boxed(
            Syntax(body, "json", theme=state.current_theme().code_theme, background_color="default"),
            name, border="approval.label", padding=(0, 1),
        )
    )
