"""Helpers for the ticket-refinement use case. The interactive flow lives in session.py."""

from __future__ import annotations

import re
from importlib import resources
from pathlib import Path


def load_system_prompt() -> str:
    return resources.files("qa_harness.prompts").joinpath("refine.md").read_text(encoding="utf-8")


def default_output_path(out_dir: Path, ticket: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", ticket).strip("_") or "ticket"
    return out_dir / f"{safe}.md"


def save(draft: str, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(draft.rstrip() + "\n", encoding="utf-8")
    return path
