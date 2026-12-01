"""The agent's file tools: read_file, list_files, search_files, write_file, edit_file.

A tool provider (definitions() / call() / is_read_only()) over one root folder,
normally the directory qa_harness was started in. Paths that resolve outside the
root (`..`, absolute paths, symlinks) are refused. The three read tools run
freely; the gate asks before write_file and edit_file. UTF-8 text files only.

Protected paths are refused before the approval gate is even asked, so a stray
"y" cannot change them. Checks use the resolved path, so `..` and symlinks do
not get around them:

- Secrets (`.env`, `.env.*`, except `.env.example`): never read, written,
  listed or searched, so their contents never reach the model.
- Write-protected (readable, never written or edited): every dotted file or
  folder and everything inside one (`.gitignore`, `.git/`, `.github/`,
  `.claude/`, `.env.example`...), judged on the path inside the project root;
  the harness's own folder (code, personas, skills and their scripts)
  wherever qa_harness is started from; `pyproject.toml`, `uv.lock`; and any
  extra glob the user passes with `--protect`.
"""

import fnmatch
import os
import re
from pathlib import Path

READ_FILE = "read_file"
LIST_FILES = "list_files"
SEARCH_FILES = "search_files"
WRITE_FILE = "write_file"
EDIT_FILE = "edit_file"
READ_ONLY = {READ_FILE, LIST_FILES, SEARCH_FILES}

SKIPPED_DIRS = {".git", ".venv", "node_modules", "__pycache__"}  # not listed or searched

HARNESS_DIR = Path(__file__).resolve().parent  # write-protected wherever the root is
SECRET_ALLOWED = {".env.example"}  # the documented template, holds no secrets
WRITE_PROTECTED_NAMES = {"pyproject.toml", "uv.lock"}
READ_LIMIT = 2000  # lines per read_file call
LINE_LIMIT = 2000  # characters per line shown
LIST_LIMIT = 500
SEARCH_LIMIT = 200

_PATH = {"type": "string", "description": "File path, relative to the project root"}

DEFINITIONS = [
    {
        "name": READ_FILE,
        "description": f"Read a text file. Returns numbered lines, at most {READ_LIMIT} per call.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": _PATH,
                "offset": {"type": "integer", "minimum": 1, "description": "First line to read (default 1)"},
                "limit": {"type": "integer", "minimum": 1, "description": "Number of lines to read"},
            },
            "required": ["path"],
            "additionalProperties": False,
        },
    },
    {
        "name": LIST_FILES,
        "description": "List the project's files whose relative path matches a glob.",
        "input_schema": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "Glob, e.g. `**/*.py` (default `**/*`)"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": SEARCH_FILES,
        "description": "Search the project's text files for a Python regex. Returns `path:line: text`.",
        "input_schema": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "Regular expression"},
                "glob": {"type": "string", "description": "Only search files matching this glob"},
            },
            "required": ["pattern"],
            "additionalProperties": False,
        },
    },
    {
        "name": WRITE_FILE,
        "description": "Create or overwrite a file, creating missing folders. Prefer edit_file for changes.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": _PATH,
                "content": {"type": "string", "description": "The complete file content"},
            },
            "required": ["path", "content"],
            "additionalProperties": False,
        },
    },
    {
        "name": EDIT_FILE,
        "description": (
            "Replace exact text in a file. old_string must occur exactly once, "
            "unless replace_all is true."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "path": _PATH,
                "old_string": {"type": "string"},
                "new_string": {"type": "string"},
                "replace_all": {"type": "boolean"},
            },
            "required": ["path", "old_string", "new_string"],
            "additionalProperties": False,
        },
    },
]


class ToolError(Exception):
    """A problem to report to the model as an error result."""


def is_secret(path):
    """True for .env and .env.* files (case-insensitive), except .env.example."""
    name = Path(path).name.lower()
    return (name == ".env" or name.startswith(".env.")) and name not in SECRET_ALLOWED


class FileTools:
    def __init__(self, root, protect=()):
        """`protect`: extra fnmatch globs over the root-relative path (e.g.
        `docs/**`, `*.lock`) that the agent may read but not write or edit."""
        self.root = Path(root).resolve()
        self.protect = tuple(protect)

    def protected_summary(self):
        """One line for the start-up banner."""
        built_in = [".env* (no read)", ".* (dotted)", f"{_display(HARNESS_DIR, self.root)}/", "pyproject.toml", "uv.lock"]
        return ", ".join(built_in + list(self.protect))

    def definitions(self):
        return DEFINITIONS

    def is_read_only(self, name):
        return name in READ_ONLY

    def call(self, name, arguments):
        """Returns (text, is_error). Never raises for bad input."""
        handler = {
            READ_FILE: self._read_file,
            LIST_FILES: self._list_files,
            SEARCH_FILES: self._search_files,
            WRITE_FILE: self._write_file,
            EDIT_FILE: self._edit_file,
        }.get(name)
        if handler is None:
            return f"unknown tool {name!r}", True
        try:
            return handler(**arguments), False
        except ToolError as exc:
            return str(exc), True
        except (TypeError, ValueError) as exc:
            return f"bad arguments for {name}: {exc}", True
        except OSError as exc:
            return f"{name} failed: {exc.strerror or exc}", True

    def _resolve(self, path, write=False):
        resolved = (self.root / path).resolve()
        if not resolved.is_relative_to(self.root):
            raise ToolError(f"{path!r} is outside the project root")
        if is_secret(resolved) or is_secret(path):
            raise ToolError(
                f"{path!r} is protected: secret files (.env) cannot be read or changed by the agent"
            )
        if write and (reason := self._write_protection(resolved)):
            raise ToolError(f"{path!r} is protected and cannot be changed by the agent ({reason})")
        return resolved

    def _write_protection(self, resolved):
        """Why the agent may not write this resolved path, or None."""
        if _is_within(resolved, HARNESS_DIR):
            return "the harness's own code, personas, skills and scripts"
        relative = resolved.relative_to(self.root)
        # Only the part inside the root counts, so a root that is itself in a dotted
        # folder (e.g. a worktree under .claude/) is still writable.
        if any(part.startswith(".") for part in relative.parts):
            return "dotted file or folder"
        if resolved.name.lower() in WRITE_PROTECTED_NAMES:
            return "dependency file"
        rel = relative.as_posix()
        for pattern in self.protect:
            if _glob_match(rel, pattern):
                return f"matches --protect {pattern!r}"
        return None

    def _walk(self):
        """(path, relative posix path) of every file under the root, skipping
        SKIPPED_DIRS and symlinks that point outside the root."""
        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = [d for d in dirnames if d not in SKIPPED_DIRS]
            for name in filenames:
                path = Path(dirpath, name)
                if is_secret(path):
                    continue  # secrets are never listed or searched
                resolved = path.resolve()
                if path.is_file() and resolved.is_relative_to(self.root) and not is_secret(resolved):
                    yield path, path.relative_to(self.root).as_posix()

    def _read_file(self, path, offset=1, limit=READ_LIMIT):
        target = self._resolve(path)
        if not target.is_file():
            raise ToolError(f"{path!r} is not a file" if target.exists() else f"{path!r} does not exist")
        lines = _read_text(target, path).splitlines()
        if not lines:
            return f"({path} is empty)"
        offset, limit = max(1, offset), max(1, min(limit, READ_LIMIT))
        if offset > len(lines):
            raise ToolError(f"offset {offset} is past the end of {path!r} ({len(lines)} lines)")
        shown = lines[offset - 1 : offset - 1 + limit]
        out = "\n".join(f"{n}\t{_clip(line)}" for n, line in enumerate(shown, offset))
        last = offset + len(shown) - 1
        if last < len(lines):
            out += f"\n({path} has {len(lines)} lines; read more with offset={last + 1})"
        return out

    def _list_files(self, pattern="**/*"):
        matches = sorted(rel for _, rel in self._walk() if _glob_match(rel, pattern))
        if not matches:
            return f"no files match {pattern!r}"
        out = "\n".join(matches[:LIST_LIMIT])
        if len(matches) > LIST_LIMIT:
            out += f"\n({len(matches) - LIST_LIMIT} more not shown; narrow the pattern)"
        return out

    def _search_files(self, pattern, glob=None):
        try:
            regex = re.compile(pattern)
        except re.error as exc:
            raise ToolError(f"bad regular expression {pattern!r}: {exc}") from None
        hits = []
        for path, rel in sorted(self._walk(), key=lambda item: item[1]):
            if glob and not _glob_match(rel, glob):
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue  # binary or unreadable
            lines = enumerate(text.splitlines(), 1)
            hits += [f"{rel}:{n}: {_clip(line)}" for n, line in lines if regex.search(line)]
            if len(hits) > SEARCH_LIMIT:
                return "\n".join(hits[:SEARCH_LIMIT]) + f"\n(more than {SEARCH_LIMIT} matches; narrow the search)"
        return "\n".join(hits) or f"no matches for {pattern!r}"

    def _write_file(self, path, content):
        target = self._resolve(path, write=True)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return f"Wrote {path}"

    def _edit_file(self, path, old_string, new_string, replace_all=False):
        target = self._resolve(path, write=True)
        if not target.is_file():
            raise ToolError(f"{path!r} does not exist; use write_file to create it")
        if not old_string:
            raise ToolError("old_string must not be empty")
        text = _read_text(target, path)
        count = text.count(old_string)
        if count == 0:
            raise ToolError(f"old_string not found in {path!r}")
        if count > 1 and not replace_all:
            raise ToolError(f"old_string occurs {count} times in {path!r}; make it unique or set replace_all")
        target.write_text(text.replace(old_string, new_string), encoding="utf-8")
        return f"Edited {path} ({count} replacement{'s' if count > 1 else ''})"


def _read_text(target, path):
    try:
        return target.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise ToolError(f"{path!r} is not a UTF-8 text file") from None


def _glob_match(relative, pattern):
    """fnmatch, where a leading `**/` may also match nothing (so `**/*.py` finds top-level files)."""
    return fnmatch.fnmatchcase(relative, pattern) or (
        pattern.startswith("**/") and fnmatch.fnmatchcase(relative, pattern[3:])
    )


def _is_within(path, folder):
    """path is folder or inside it; case-insensitive, for case-insensitive file systems."""
    path_text, folder_text = path.as_posix().lower(), folder.as_posix().lower()
    return path_text == folder_text or path_text.startswith(folder_text + "/")


def _display(path, root):
    """path relative to root if inside it, else absolute (for messages)."""
    return path.relative_to(root).as_posix() if path.is_relative_to(root) else path.as_posix()


def _clip(line):
    return line if len(line) <= LINE_LIMIT else line[:LINE_LIMIT] + " [...]"
