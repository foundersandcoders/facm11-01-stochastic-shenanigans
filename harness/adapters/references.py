"""ReferenceSource: the reference documents skills point the agent at.

Skills name references in their metadata (`references: example-mapping, gherkin/rule`)
and the agent reads them with the load_reference tool. A reference name is a path
under the root without the `.md` suffix:

    gherkin                 every file in docs/reference/gherkin/
    gherkin/*               the same
    gherkin/rule            docs/reference/gherkin/rule.md
    data/blns.txt           a non-Markdown file keeps its suffix

The default, LocalReferences, reads docs/reference/ (see its README). Another source
(a docs service, say) is a new class with the same two methods.
"""

from pathlib import Path
from typing import Protocol

REFERENCES_DIR = Path(__file__).parents[2] / "docs" / "reference"
SKIPPED = {"README.md", "sources.yaml"}  # about the folder, not reference material
MAX_CHARS = 60_000  # a larger file is cut, so one call can't flood the context


class ReferenceSource(Protocol):
    name: str
    version: str

    def list(self, ids) -> list[str]:
        """Every reference name the ids cover, sorted; unknown ids cover nothing."""

    def read(self, name) -> str:
        """One reference's text. Raises KeyError for an unknown name."""


def _safe(name):
    """A relative name inside the root that isn't private (_originals) or hidden."""
    parts = name.split("/") if isinstance(name, str) else [""]
    return all(part and not part.startswith(("_", ".")) for part in parts)


def _name(path, root):
    relative = path.relative_to(root).as_posix()
    return relative[: -len(".md")] if relative.endswith(".md") else relative


class LocalReferences:
    """Reference files on disk (default: docs/reference/)."""

    name = "local"
    version = "1"

    def __init__(self, root=REFERENCES_DIR):
        self.root = Path(root)

    def _files(self, folder):
        return [
            p
            for p in folder.rglob("*")
            if p.is_file()
            and p.name not in SKIPPED
            and not any(part.startswith(("_", ".")) for part in p.relative_to(self.root).parts)
        ]

    def _path(self, name):
        """The file for one reference name, or None (never outside the root)."""
        if not _safe(name):
            return None
        for candidate in (self.root / f"{name}.md", self.root / name):
            if candidate.is_file() and candidate.name not in SKIPPED:
                return candidate
        return None

    def list(self, ids):
        names = set()
        for ref_id in ids:
            ref_id = ref_id.removesuffix("/*")
            if self._path(ref_id):
                names.add(ref_id)
                continue
            folder = self.root / ref_id
            if _safe(ref_id) and folder.is_dir():
                names |= {_name(p, self.root) for p in self._files(folder)}
        return sorted(names)

    def read(self, name):
        path = self._path(name)
        if path is None:
            raise KeyError(name)
        text = path.read_text(encoding="utf-8", errors="replace")
        if len(text) > MAX_CHARS:
            text = text[:MAX_CHARS] + f"\n\n[cut at {MAX_CHARS} characters]"
        return text
