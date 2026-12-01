"""The skill convention: parsing and checks shared by the loader and the validator
CLI (validate.py), so the harness and the check can never disagree.

A skill is a folder `<name>/` holding `<name>.md`, which starts with a header:

    ---
    description: One line on what the skill does
    assigned_roles: qa, dev          (optional; missing or empty = every persona)
    assigned_tools: check_markers    (optional; scripts in <name>/tools/, in this order)
    template: tickets                (optional; ONE folder under docs/templates/)
    ---
    <instructions>

A template folder holds `template.md` files, directly or one level down; each is
loadable by name: docs/templates/tickets/story/template.md is "tickets/story".
"""

import logging
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

log = logging.getLogger(__name__)

SKILLS_DIR = Path(__file__).parent
TEMPLATES_DIR = Path(__file__).parents[2] / "docs" / "templates"
TEMPLATE_FILE = "template.md"
NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")  # skill and role names
TOOL_RE = re.compile(r"^[a-z][a-z0-9_]*$")  # tool script names (Python modules)
MAX_NAME_LENGTH = 50
MAX_WORDS_ENV = "SKILLS_MAX_WORDS_SIZE"
DEFAULT_MAX_WORDS = 1000
FIELDS = ("description", "assigned_roles", "assigned_tools", "template")
LIST_SEPARATOR = ", "


@dataclass
class Inspection:
    """What one skill folder contains, and what is wrong with it."""

    name: str
    description: str = ""
    assigned_roles: tuple = ()
    tools: tuple = ()  # (name, path) of available tools, in assigned order
    missing_tools: tuple = ()  # (name, reason) of assigned tools that are unavailable
    template: str = ""  # the template folder named in the header ("" = none)
    templates: tuple = ()  # (name, path) of loadable templates, sorted, e.g. ("tickets/bug", ...)
    missing_template: str = ""  # why the named template folder is unavailable ("" = fine)
    body: str = ""
    errors: list = field(default_factory=list)  # any error means the skill is skipped


def max_words():
    """The word limit per skill body: SKILLS_MAX_WORDS_SIZE if valid, else 1000."""
    raw = os.environ.get(MAX_WORDS_ENV)
    if raw is None:
        return DEFAULT_MAX_WORDS
    try:
        value = int(raw)
    except ValueError:
        value = 0
    if value <= 0:
        log.warning(
            "%s=%r is not a positive integer; using %d", MAX_WORDS_ENV, raw, DEFAULT_MAX_WORDS
        )
        return DEFAULT_MAX_WORDS
    return value


def skill_dirs(root):
    """Every skill folder under root, sorted by name (skips _private and .hidden)."""
    root = Path(root)
    if not root.is_dir():
        return []
    return sorted(
        p for p in root.iterdir() if p.is_dir() and not p.name.startswith(("_", "."))
    )


def parse(text):
    """Split a skill file into (header dict, body). Raises ValueError if malformed."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("must start with a '---' header line")
    try:
        end = next(i for i, line in enumerate(lines[1:], 1) if line.strip() == "---")
    except StopIteration:
        raise ValueError("header is not closed with '---'") from None
    header = {}
    for line in lines[1:end]:
        if not line.strip():
            continue
        key, sep, value = line.partition(":")
        key = key.strip()
        if not sep:
            raise ValueError(f"header line is not 'key: value': {line!r}")
        if key not in FIELDS:
            raise ValueError(f"unknown header field {key!r} (allowed: {', '.join(FIELDS)})")
        if key in header:
            raise ValueError(f"header field {key!r} appears twice")
        header[key] = value.strip()
    return header, "\n".join(lines[end + 1 :]).strip()


def parse_list(value):
    """Parse 'a, b, c' into a tuple. Returns (items, problem or None)."""
    if not value:
        return (), None
    items = value.split(LIST_SEPARATOR)
    for item in items:
        if not item or item != item.strip() or "," in item:
            return (), f"{value!r} must be items separated by a comma and one space, e.g. 'qa, dev'"
    return tuple(items), None


def name_problem(name, kind="skill name"):
    if len(name) > MAX_NAME_LENGTH:
        return f"{kind} {name!r} is longer than {MAX_NAME_LENGTH} characters"
    if not NAME_RE.match(name):
        return f"{kind} {name!r} must be lowercase words joined by single hyphens, e.g. 'jira-task'"
    return None


def tool_problem(path):
    """Why a tool script is unavailable, or None if it exists and compiles."""
    if not path.is_file():
        return f"tools/{path.name} not found"
    try:
        compile(path.read_text(encoding="utf-8"), str(path), "exec")
    except SyntaxError as exc:
        return f"tools/{path.name} has a syntax error on line {exc.lineno}"
    except (UnicodeDecodeError, ValueError) as exc:
        return f"tools/{path.name} cannot be read: {exc}"
    return None


def find_templates(name, templates_dir=TEMPLATES_DIR):
    """Templates in docs/templates/<name>/. Returns (((name, path), ...), problem or "")."""
    folder = Path(templates_dir) / name
    if not folder.is_dir():
        return (), f"docs/templates/{name}/ not found"
    found = []
    if (folder / TEMPLATE_FILE).is_file():
        found.append((name, folder / TEMPLATE_FILE))
    for sub in sorted(p for p in folder.iterdir() if p.is_dir()):
        if (sub / TEMPLATE_FILE).is_file():
            found.append((f"{name}/{sub.name}", sub / TEMPLATE_FILE))
    if not found:
        return (), f"docs/templates/{name}/ has no {TEMPLATE_FILE}"
    return tuple(found), ""


def inspect_skill(folder, word_limit=None, templates_dir=TEMPLATES_DIR):
    """Read and check one skill folder. Never raises for a bad skill."""
    folder = Path(folder)
    found = Inspection(name=folder.name)
    if problem := name_problem(folder.name):
        found.errors.append(problem)
    md = folder / f"{folder.name}.md"
    if not md.is_file():
        found.errors.append(f"{md.name} not found (the file must have the folder's name)")
        return found
    try:
        header, body = parse(md.read_text(encoding="utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        found.errors.append(f"{md.name}: {exc}")
        return found

    found.description, found.body = header.get("description", ""), body
    if not found.description:
        found.errors.append("header needs a non-empty 'description'")
    if not body:
        found.errors.append("skill body is empty")
    limit = word_limit or max_words()
    if (words := len(body.split())) > limit:
        found.errors.append(f"body has {words} words; the limit is {limit} ({MAX_WORDS_ENV})")

    roles, problem = parse_list(header.get("assigned_roles", ""))
    if problem:
        found.errors.append(f"assigned_roles: {problem}")
    for role in roles:
        if role_problem := name_problem(role, kind="role"):
            found.errors.append(f"assigned_roles: {role_problem}")
    found.assigned_roles = roles

    tool_names, problem = parse_list(header.get("assigned_tools", ""))
    if problem:
        found.errors.append(f"assigned_tools: {problem}")
    tools, missing = [], []
    for name in tool_names:
        if not TOOL_RE.match(name):
            found.errors.append(
                f"assigned_tools: {name!r} must be a Python module name "
                "(lowercase, digits, underscores), without '.py'"
            )
            continue
        path = folder / "tools" / f"{name}.py"
        if reason := tool_problem(path):
            missing.append((name, reason))
        else:
            tools.append((name, path))
    found.tools, found.missing_tools = tuple(tools), tuple(missing)

    template = header.get("template", "")
    if "," in template:
        found.errors.append(f"template: {template!r} must name one template folder only")
    elif template:
        if problem := name_problem(template, kind="template"):
            found.errors.append(f"template: {problem}")
        else:
            found.template = template
            found.templates, found.missing_template = find_templates(template, templates_dir)
    return found


def check(root=SKILLS_DIR, templates_dir=TEMPLATES_DIR):
    """Every problem under root, as '<skill>: <problem>' lines. Unavailable tools and
    templates count as problems here, so CI catches them."""
    limit = max_words()
    problems = []
    for folder in skill_dirs(root):
        found = inspect_skill(folder, limit, templates_dir)
        problems += [f"{found.name}: {e}" for e in found.errors]
        problems += [
            f"{found.name}: assigned tool {name!r} is not available ({reason})"
            for name, reason in found.missing_tools
        ]
        if found.missing_template:
            problems.append(
                f"{found.name}: template {found.template!r} is not available "
                f"({found.missing_template})"
            )
    return problems
