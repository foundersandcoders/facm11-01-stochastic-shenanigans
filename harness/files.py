"""The agent's file tools: read, list, search, write and edit files in one folder.

A tool provider (definitions() / call() / is_read_only()) rooted at one folder,
normally the directory qa_harness was started in. Every path is resolved inside
that root; anything that lands outside it (`..`, absolute paths, symlinks) is
refused. read_file, list_files and search_files are read-only, so the approval
gate runs them straight away; write_file and edit_file change files, so the
gate asks first (or needs --allow / --yolo).

An MVP: no shell, no delete or move, text files only (UTF-8).
"""

import fnmatch
import re
from pathlib import Path

READ_FILE = "read_file"
LIST_FILES = "list_files"
SEARCH_FILES = "search_files"
WRITE_FILE = "write_file"
EDIT_FILE = "edit_file"
READ_ONLY = {READ_FILE, LIST_FILES, SEARCH_FILES}

# Folders that are never listed or searched (they are still readable by path).
SKIPPED_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache"}
READ_LIMIT = 2000  # lines per read_file call
LINE_LIMIT = 2000  # characters per line shown by read_file / search_files
LIST_LIMIT = 500  # paths per list_files call
SEARCH_LIMIT = 200  # matching lines per search_files call

_PATH = {"type": "string", "description": "File path, relative to the project root"}

DEFINITIONS = [
    {
        "name": READ_FILE,
        "description": (
            "Read a text file in the project. Returns numbered lines (`<n>\\t<line>`). "
            f"At most {READ_LIMIT} lines per call; use offset and limit to page through long files."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "path": _PATH,
                "offset": {"type": "integer", "minimum": 1, "description": "First line to read (1-based, default 1)"},
                "limit": {"type": "integer", "minimum": 1, "description": f"Number of lines (default and max {READ_LIMIT})"},
            },
            "required": ["path"],
            "additionalProperties": False,
        },
    },
    {
        "name": LIST_FILES,
        "description": (
            "List files in the project whose path matches a glob, e.g. `**/*.py` or `tests/*`. "
            f"Paths are relative to the project root, sorted. Skips {', '.join(sorted(SKIPPED_DIRS))}. "
            f"At most {LIST_LIMIT} paths."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "Glob over relative paths (default `**/*`, every file)"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": SEARCH_FILES,
        "description": (
            "Search the project's text files for a regular expression (Python syntax). "
            f"Returns `path:line: text` for each matching line, at most {SEARCH_LIMIT}."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "Regular expression to look for"},
                "glob": {"type": "string", "description": "Only search files matching this glob, e.g. `**/*.py`"},
                "ignore_case": {"type": "boolean", "description": "Case-insensitive match (default false)"},
            },
            "required": ["pattern"],
            "additionalProperties": False,
        },
    },
    {
        "name": WRITE_FILE,
        "description": (
            "Create a file, or replace a whole file, with the given content. Creates missing folders. "
            "To change part of an existing file, prefer edit_file."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "path": _PATH,
                "content": {"type": "string", "description": "The complete new file content"},
            },
            "required": ["path", "content"],
            "additionalProperties": False,
        },
    },
    {
        "name": EDIT_FILE,
        "description": (
            "Replace exact text in an existing file. old_string must match the file exactly "
            "(whitespace included) and occur exactly once, unless replace_all is true. "
            "Read the file first so the match is exact."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "path": _PATH,
                "old_string": {"type": "string", "description": "Text to replace"},
                "new_string": {"type": "string", "description": "Text to put in its place"},
                "replace_all": {"type": "boolean", "description": "Replace every occurrence (default false)"},
            },
            "required": ["path", "old_string", "new_string"],
            "additionalProperties": False,
        },
    },
]


class ToolError(Exception):
    """A problem to report to the model as an error result."""


class FileTools:
    """File tools over one root folder."""

    def __init__(self, root):
        self.root = Path(root).resolve()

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
        if not isinstance(arguments, dict):
            return "arguments must be an object", True
        try:
            return handler(**arguments), False
        except ToolError as exc:
            return str(exc), True
        except TypeError as exc:  # missing or unexpected arguments
            return f"bad arguments for {name}: {exc}", True
        except OSError as exc:
            return f"{name} failed: {exc.strerror or exc}", True

    # --- paths ------------------------------------------------------------

    def _resolve(self, path):
        if not isinstance(path, str) or not path.strip():
            raise ToolError("path must be a non-empty string")
        resolved = (self.root / path).resolve()
        if not resolved.is_relative_to(self.root):
            raise ToolError(f"{path!r} is outside the project root; only files under it can be used")
        return resolved

    def _relative(self, path):
        return path.relative_to(self.root).as_posix()

    def _walk(self):
        """Every file under the root, sorted, skipping SKIPPED_DIRS and symlinks
        that point outside the root."""
        for path in sorted(self.root.rglob("*")):
            relative = path.relative_to(self.root)
            if any(part in SKIPPED_DIRS for part in relative.parts[:-1]):
                continue
            if path.is_file() and path.resolve().is_relative_to(self.root):
                yield path, relative.as_posix()

    # --- read-only tools ---------------------------------------------------

    def _read_file(self, path, offset=1, limit=READ_LIMIT):
        target = self._resolve(path)
        if not target.is_file():
            raise ToolError(f"{path!r} is not a file" if target.exists() else f"{path!r} does not exist")
        text = _read_text(target, path)
        lines = text.splitlines()
        if not lines:
            return f"({path} is empty)"
        offset, limit = max(1, int(offset)), max(1, min(int(limit), READ_LIMIT))
        if offset > len(lines):
            raise ToolError(f"offset {offset} is past the end of {path!r} ({len(lines)} lines)")
        shown = lines[offset - 1 : offset - 1 + limit]
        out = "\n".join(f"{n}\t{_clip(line)}" for n, line in enumerate(shown, offset))
        last = offset + len(shown) - 1
        if last < len(lines):
            out += f"\n({path} has {len(lines)} lines; read more with offset={last + 1})"
        return out

    def _list_files(self, pattern="**/*"):
        matches = [rel for _, rel in self._walk() if _glob_match(rel, pattern)]
        if not matches:
            return f"no files match {pattern!r}"
        out = "\n".join(matches[:LIST_LIMIT])
        if len(matches) > LIST_LIMIT:
            out += f"\n({len(matches) - LIST_LIMIT} more not shown; narrow the pattern)"
        return out

    def _search_files(self, pattern, glob=None, ignore_case=False):
        try:
            regex = re.compile(pattern, re.IGNORECASE if ignore_case else 0)
        except re.error as exc:
            raise ToolError(f"bad regular expression {pattern!r}: {exc}") from None
        hits = []
        for path, rel in self._walk():
            if glob and not _glob_match(rel, glob):
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue  # binary or unreadable: not searchable
            for n, line in enumerate(text.splitlines(), 1):
                if regex.search(line):
                    hits.append(f"{rel}:{n}: {_clip(line)}")
                    if len(hits) > SEARCH_LIMIT:
                        break
            if len(hits) > SEARCH_LIMIT:
                break
        if not hits:
            return f"no matches for {pattern!r}"
        if len(hits) > SEARCH_LIMIT:
            return "\n".join(hits[:SEARCH_LIMIT]) + f"\n(more than {SEARCH_LIMIT} matches; narrow the search)"
        return "\n".join(hits)

    # --- write tools -------------------------------------------------------

    def _write_file(self, path, content):
        target = self._resolve(path)
        if target.is_dir():
            raise ToolError(f"{path!r} is a folder")
        if not isinstance(content, str):
            raise ToolError("content must be a string")
        existed = target.exists()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        verb = "Replaced" if existed else "Created"
        return f"{verb} {self._relative(target)} ({len(content.splitlines())} lines)"

    def _edit_file(self, path, old_string, new_string, replace_all=False):
        target = self._resolve(path)
        if not target.is_file():
            raise ToolError(f"{path!r} does not exist; use write_file to create it")
        if not old_string:
            raise ToolError("old_string must not be empty")
        if old_string == new_string:
            raise ToolError("old_string and new_string are the same")
        text = _read_text(target, path)
        count = text.count(old_string)
        if count == 0:
            raise ToolError(f"old_string not found in {path!r}; read the file and copy the text exactly")
        if count > 1 and not replace_all:
            raise ToolError(
                f"old_string occurs {count} times in {path!r}; add surrounding text to make it "
                "unique, or set replace_all"
            )
        target.write_text(text.replace(old_string, new_string), encoding="utf-8")
        return f"Edited {self._relative(target)} ({count} replacement{'s' if count > 1 else ''})"


def _read_text(target, path):
    try:
        return target.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise ToolError(f"{path!r} is not a UTF-8 text file") from None


def _glob_match(relative, pattern):
    """fnmatch over the relative path, where `**/` may also match nothing, so
    `**/*.py` finds top-level files too."""
    pattern = pattern.strip().removeprefix("./") or "**/*"
    return fnmatch.fnmatchcase(relative, pattern) or (
        pattern.startswith("**/") and fnmatch.fnmatchcase(relative, pattern[3:])
    )


def _clip(line):
    return line if len(line) <= LINE_LIMIT else line[:LINE_LIMIT] + " [...]"
