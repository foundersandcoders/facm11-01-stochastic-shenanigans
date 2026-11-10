"""Use case #1: pull a ticket and refine acceptance criteria + test strategy with the user."""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from importlib import resources
from pathlib import Path

from .llm import Message
from .loop import AgentLoop, Context

HELP = """\
Type feedback or answers to refine the draft. Commands:
  /save [path]   write the current draft to a file
  /done          save and exit
  /quit          exit without saving
  /help          show this message"""

# Prompt callable: returns the user's line, or None on EOF (Ctrl-D).
Ask = Callable[[str], Awaitable[str | None]]
Say = Callable[[str], None]


def load_system_prompt() -> str:
    return resources.files("qa_harness.prompts").joinpath("refine.md").read_text(encoding="utf-8")


def default_output_path(out_dir: Path, ticket: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", ticket).strip("_") or "ticket"
    return out_dir / f"{safe}.md"


def save(draft: str, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(draft.rstrip() + "\n", encoding="utf-8")
    return path


async def refine(
    ticket: str,
    loop: AgentLoop,
    ctx: Context,
    *,
    ask: Ask | None,
    say: Say,
    out_path: Path,
) -> Path | None:
    """Run the first pass, then (if ``ask`` is given) iterate on user feedback.

    Returns the path the draft was saved to, or None if the user quit without saving.
    """
    ctx.messages.append(
        Message(
            role="user",
            text=f"Refine this ticket: {ticket}\n(Treat it as an ID, key, or URL in the connected tracker.)",
        )
    )
    say("Fetching ticket and drafting...")
    draft = (await loop.run(ctx)).text
    say("\n" + draft)

    if ask is None:
        return save(draft, out_path)

    say("\n" + HELP)
    while True:
        line = await ask("\n> ")
        if line is None or line.strip() == "/done":
            return save(draft, out_path)
        line = line.strip()
        if not line:
            continue
        if line == "/quit":
            return None
        if line == "/help":
            say(HELP)
        elif line.startswith("/save"):
            target = Path(line[5:].strip()) if line[5:].strip() else out_path
            say(f"Saved to {save(draft, target)}")
        elif line.startswith("/"):
            say(f"Unknown command {line.split()[0]!r}. Type /help.")
        else:
            checkpoint = len(ctx.messages)
            ctx.messages.append(Message(role="user", text=line))
            say("Revising...")
            try:
                draft = (await loop.run(ctx)).text
            except Exception as e:  # keep the session (and the last good draft) alive
                del ctx.messages[checkpoint:]  # roll back the failed turn
                say(f"Revision failed: {e}\nYour last draft is unchanged; try again or /done.")
                continue
            say("\n" + draft)
