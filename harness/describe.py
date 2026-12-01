"""Plain-English descriptions of tool calls, built only from the real arguments.

    describe("jira__jira_update_issue", {"issue_key": "STOS-9",
             "fields": '{"issuetype": {"name": "Bug"}}', "return_fields": "..."})
    -> Description(action="Update STOS-9", system="Jira",
                   details=[("Issue type", "Bug")])

Wording comes from harness/approvals.yaml. Tools it doesn't list still read
reasonably: the tool name becomes the sentence ("jira_link_issues" -> "Link
issues") and the arguments become labelled lines. JSON passed as a string
(Jira's `fields`) is unpacked, {"name": "Bug"}-style wrappers become "Bug",
and plumbing arguments are hidden. Nothing here is written by the model, so
what the user approves is exactly what will run (design decision 2 in
docs/specs/stos-11-cli-theme.md).
"""

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

APPROVALS_FILE = Path(__file__).parent / "approvals.yaml"
EMPTY = (None, "", [], {})
WRAPPER_KEYS = {"name", "value", "key", "id", "displayName"}
DOUBLED = {"get", "set", "put", "run", "stop", "plan"}  # get -> getting


@dataclass
class Description:
    action: str  # "Update STOS-9"
    system: str = ""  # "Jira"; "" for local tools
    details: list = field(default_factory=list)  # (label, value) pairs
    dangerous: bool = False

    @property
    def sentence(self):
        """'Update STOS-9 in Jira'"""
        return f"{self.action} in {self.system}" if self.system else self.action

    @property
    def progress(self):
        """'Updating STOS-9 in Jira…', for the spinner while the tool runs."""
        first, _, rest = self.sentence.partition(" ")
        return f"{gerund(first)} {rest}".rstrip() + "…"


@lru_cache(maxsize=1)
def wording():
    with open(APPROVALS_FILE, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return {
        "systems": data.get("systems") or {},
        "tools": data.get("tools") or {},
        "labels": {k.lower(): v for k, v in (data.get("labels") or {}).items()},
        "hidden": set(data.get("hidden") or ()),
        "dangerous_words": set(data.get("dangerous_words") or ()),
        "dangerous_tools": set(data.get("dangerous_tools") or ()),
        "max_lines": int(data.get("max_lines") or 6),
    }


def describe(name, arguments):
    words = wording()
    system, tool = _split(name, words["systems"])
    values = {k: _unwrap(_maybe_json(v)) for k, v in (arguments or {}).items()} if isinstance(arguments, dict) else {}
    action, used = _action(tool, values, words)
    details = []
    for key, value in values.items():
        if key in words["hidden"] or key in used or value in EMPTY:
            continue
        if isinstance(value, dict):  # e.g. Jira's `fields`: one line per field
            details += [(label(k), _text(v)) for k, v in value.items() if k not in words["hidden"] and v not in EMPTY]
        else:
            details.append((label(key), _text(value)))
    return Description(action=action, system=system, details=details, dangerous=is_dangerous(name))


def is_dangerous(name):
    words = wording()
    tool = name.partition("__")[2] or name
    return name in words["dangerous_tools"] or tool in words["dangerous_tools"] or bool(
        set(tool.lower().split("_")) & words["dangerous_words"]
    )


def label(key):
    known = wording()["labels"].get(key.lower())
    if known:
        return known
    text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", key).replace("_", " ").strip()
    return text[:1].upper() + text[1:].lower()


def gerund(verb):
    """Update -> Updating, Get -> Getting, Read -> Reading."""
    lower = verb.lower()
    if lower in DOUBLED:
        ing = lower + lower[-1] + "ing"
    elif lower.endswith("e") and not lower.endswith(("ee", "ye")):
        ing = lower[:-1] + "ing"
    else:
        ing = lower + "ing"
    return ing.capitalize() if verb[:1].isupper() else ing


def _split(name, systems):
    server, sep, tool = name.partition("__")
    if not sep:
        return "", name
    return systems.get(server, server.replace("_", " ").title()), tool


def _action(tool, values, words):
    """(sentence, argument names it already mentions)."""
    template = words["tools"].get(tool)
    if template:
        names = set(re.findall(r"{(\w+)}", template))
        if all(values.get(n) not in EMPTY for n in names):
            return template.format(**{n: _short(values[n]) for n in names}), names
    return _generic(tool, values, words)


def _generic(tool, values, words):
    parts = tool.split("_")
    if len(parts) > 1 and parts[0].lower() in words["systems"]:  # jira_link_issues -> link issues
        parts = parts[1:]
    sentence = " ".join(parts).capitalize()
    for key in ("issue_key", "key", "path", "id"):
        if isinstance(values.get(key), str) and values[key]:
            return f"{sentence} {values[key]}", {key}
    return sentence, set()


def _maybe_json(value):
    if isinstance(value, str) and value.strip()[:1] in ("{", "["):
        try:
            return json.loads(value)
        except ValueError:
            return value
    return value


def _unwrap(value):
    """{"name": "Bug"} -> "Bug", all the way down."""
    if isinstance(value, dict):
        if len(value) == 1 and next(iter(value)) in WRAPPER_KEYS:
            return _unwrap(next(iter(value.values())))
        return {k: _unwrap(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_unwrap(v) for v in value]
    return value


def _short(value):
    """A value inside a sentence: one line."""
    return _text(value).splitlines()[0] if _text(value) else ""


def _text(value):
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, list):
        return ", ".join(_text(v) for v in value)
    if isinstance(value, dict):
        return ", ".join(f"{label(k)}: {_text(v)}" for k, v in value.items())
    text = str(value).strip()
    lines = text.splitlines()
    limit = wording()["max_lines"]
    if len(lines) > limit:
        text = "\n".join(lines[:limit]) + f"\n… ({len(lines) - limit} more lines)"
    return text
