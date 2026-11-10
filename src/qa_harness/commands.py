"""Slash commands. Each is a function registered by name; the Session dispatches to them.

Add a command by writing one decorated function here. /help is generated from the registry.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .session import Session

Handler = Callable[["Session", str], Awaitable[None]]


@dataclass(frozen=True)
class Command:
    name: str
    usage: str
    help: str
    run: Handler


REGISTRY: dict[str, Command] = {}


def command(name: str, usage: str, help: str) -> Callable[[Handler], Handler]:
    def deco(fn: Handler) -> Handler:
        REGISTRY[name] = Command(name, usage, help, fn)
        return fn

    return deco


@command("refine", "/refine <ticket>", "Fetch a ticket and draft acceptance criteria + test strategy")
async def refine_cmd(s: Session, arg: str) -> None:
    ticket = arg or (await s.ask("Ticket ID or URL: ") or "").strip()
    if not ticket:
        s.say("No ticket given.")
        return
    await s.start_refinement(ticket)


@command("save", "/save [path]", "Save the current draft (default: qa-output/<ticket>.md)")
async def save_cmd(s: Session, arg: str) -> None:
    if not s.draft:
        s.say("Nothing to save yet. Run /refine <ticket> first.")
        return
    s.say(f"Saved to {s.save(arg or None)}")


@command("done", "/done", "Save the draft and exit")
async def done_cmd(s: Session, arg: str) -> None:
    if s.draft and not s.saved:
        s.say(f"Saved to {s.save(None)}")
    s.running = False


@command("quit", "/quit", "Exit (asks first if the draft is unsaved)")
async def quit_cmd(s: Session, arg: str) -> None:
    if s.draft and not s.saved and not await s.confirm("Discard the unsaved draft?"):
        return
    s.running = False


@command("help", "/help", "Show commands")
async def help_cmd(s: Session, arg: str) -> None:
    width = max(len(c.usage) for c in REGISTRY.values())
    lines = [f"  {c.usage.ljust(width)}  {c.help}" for c in REGISTRY.values()]
    s.say("Commands:\n" + "\n".join(lines) + "\nAny other text is feedback on the current draft.")
