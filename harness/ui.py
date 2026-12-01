"""Terminal styling for everything the harness says to the user (stderr).

All status lines go through `status()` so styling is switched on or off in one
place. Styling is off when stderr is not a terminal, when NO_COLOR is set
(both handled by Rich), or after `set_plain()` (the --plain flag). The text is
the same either way, `[tag] message`, so logs and greps keep working.

The model's reply is not styled here: it streams to stdout as plain text, so
pipes and --json output are never affected.
"""

import json

from rich.console import Console
from rich.panel import Panel
from rich.syntax import Syntax
from rich.text import Text

TAG_STYLES = {
    "error": "bold red",
    "stopped": "bold yellow",
    "approve": "bold magenta",
    "persona": "bold cyan",
    "skills": "cyan",
    "mcp": "blue",
    "files": "blue",
}

# stderr=True makes Rich look up sys.stderr on every write, so redirection
# (and pytest's capsys) still works after import.
console = Console(stderr=True, highlight=False)


def set_plain(plain=True):
    """Turn colour and boxes off (or back on) for the rest of the run."""
    global console
    console = Console(stderr=True, highlight=False, no_color=plain, emoji=False)
    console.plain = plain


def is_plain():
    return getattr(console, "plain", False) or console.no_color or not console.is_terminal


def status(tag, message="", style=None):
    """Print `[tag] message`, with the tag coloured. Text is never parsed as
    Rich markup, so brackets in messages are safe."""
    line = Text.assemble((f"[{tag}]", style or TAG_STYLES.get(tag.split(":")[0], "dim")))
    if message:
        line.append(f" {message}")
    console.print(line, soft_wrap=True)  # never break long paths across lines


def blank():
    console.print()


def menu(title, options):
    """Numbered list of (key, label) pairs."""
    console.print(Text(title, style="bold"))
    for i, (key, label) in enumerate(options, 1):
        console.print(Text.assemble(f"  {i}. ", (f"{key:<4}", "bold cyan"), f" {label}"))


def tool_call(name, arguments):
    """Show a tool call that needs approval: name plus its arguments as JSON."""
    body = json.dumps(arguments, indent=2, ensure_ascii=False)
    console.print()
    if is_plain():
        status("approve", name)
        console.print(body, markup=False, soft_wrap=True)
        return
    console.print(
        Panel(
            Syntax(body, "json", theme="ansi_dark", background_color="default"),
            title=Text(f"approve: {name}", style=TAG_STYLES["approve"]),
            title_align="left",
            border_style="magenta",
            expand=False,
        )
    )
