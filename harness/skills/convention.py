"""The skill convention: parsing and checks shared by the loader and the validator
CLI (validate.py), so the harness and the check can never disagree.

Skills follow the open Agent Skills format (https://agentskills.io/specification).
A skill is a folder holding `SKILL.md`: YAML frontmatter, then Markdown instructions.

    harness/skills/jira-create-ticket/
      SKILL.md
      scripts/            (optional) helper scripts

    ---
    name: jira-create-ticket          (required; must equal the folder name)
    description: What it does and when to use it   (required; max 1024 characters)
    license: ...                      (optional, spec)
    compatibility: ...                (optional, spec; max 500 characters)
    allowed-tools: ...                (optional, spec; space-separated string)
    metadata:                         (optional, spec; string keys -> string values)
      assigned_roles: qa, dev         harness: personas (missing or empty = every persona)
      assigned_scripts: check_markers harness: scripts/<name>.py, in this order
      template: tickets               harness: ONE folder under docs/templates/
      references: gherkin, invest     harness: names under docs/reference/ (see its README)
    ---
    <instructions>

The harness's own fields live under `metadata`, which the spec reserves for
properties it does not define, so our skills stay valid for other tools.

A template folder holds `template.md` files, directly or one level down; each is
loadable by name: docs/templates/tickets/story/template.md is "tickets/story".
"""

import logging
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from harness.adapters.references import REFERENCES_DIR, LocalReferences

log = logging.getLogger(__name__)

SKILLS_DIR = Path(__file__).parent
SKILL_FILE = "SKILL.md"
SCRIPTS_DIR = "scripts"
TEMPLATES_DIR = Path(__file__).parents[2] / "docs" / "templates"
TEMPLATE_FILE = "template.md"

NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")  # skill, role and template names
SCRIPT_RE = re.compile(r"^[a-z][a-z0-9_]*$")  # script names (Python modules)
MAX_NAME_LENGTH = 50  # team rule; stricter than the spec's 64, so still spec-valid
MAX_DESCRIPTION_LENGTH = 1024  # spec
MAX_COMPATIBILITY_LENGTH = 500  # spec
MAX_WORDS_ENV = "SKILLS_MAX_WORDS_SIZE"
DEFAULT_MAX_WORDS = 1000

SPEC_FIELDS = ("name", "description", "license", "compatibility", "metadata", "allowed-tools")
ROLES, SCRIPTS, TEMPLATE, REFERENCES = (  # metadata keys
    "assigned_roles",
    "assigned_scripts",
    "template",
    "references",
)
LIST_SEPARATOR = ", "


@dataclass
class Inspection:
    """What one skill folder contains, and what is wrong with it."""

    name: str
    description: str = ""
    assigned_roles: tuple = ()
    scripts: tuple = ()  # (name, path) of available scripts, in assigned order
    missing_scripts: tuple = ()  # (name, reason) of assigned scripts that are unavailable
    template: str = ""  # the template folder named in metadata ("" = none)
    templates: tuple = ()  # (name, path) of loadable templates, sorted, e.g. ("tickets/bug", ...)
    missing_template: str = ""  # why the named template folder is unavailable ("" = fine)
    references: tuple = ()  # reference names the skill's ids cover, sorted, e.g. ("gherkin/rule",)
    missing_references: tuple = ()  # declared ids that cover no file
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
    """Split SKILL.md into (frontmatter dict, body). Raises ValueError if malformed."""
    # Split on newlines only: str.splitlines() also breaks on \x1e, \u2028 and
    # friends, which would rewrite them inside the body (found by Hypothesis).
    lines = [line.removesuffix("\r") for line in text.split("\n")]
    if not lines or lines[0].strip() != "---":
        raise ValueError("must start with '---' YAML frontmatter")
    try:
        end = next(i for i, line in enumerate(lines[1:], 1) if line.strip() == "---")
    except StopIteration:
        raise ValueError("frontmatter is not closed with '---'") from None
    try:
        frontmatter = yaml.safe_load("\n".join(lines[1:end])) or {}
    except yaml.YAMLError as exc:
        problem = str(exc).splitlines()[0]
        raise ValueError(f"frontmatter is not valid YAML ({problem}); quote values with ': '") from None
    if not isinstance(frontmatter, dict):
        raise ValueError("frontmatter must be a YAML mapping of 'key: value' lines")
    unknown = [k for k in frontmatter if k not in SPEC_FIELDS]
    if unknown:
        raise ValueError(
            f"unknown frontmatter field(s) {', '.join(map(repr, unknown))}; allowed: "
            f"{', '.join(SPEC_FIELDS)} (harness fields go under 'metadata')"
        )
    return frontmatter, "\n".join(lines[end + 1 :]).strip()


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


def script_problem(path):
    """Why a script is unavailable, or None if it exists and compiles (never runs it)."""
    where = f"{SCRIPTS_DIR}/{path.name}"
    if not path.is_file():
        return f"{where} not found"
    try:
        compile(path.read_text(encoding="utf-8"), str(path), "exec")
    except SyntaxError as exc:
        return f"{where} has a syntax error on line {exc.lineno}"
    except (UnicodeDecodeError, ValueError) as exc:
        return f"{where} cannot be read: {exc}"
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


def _check_spec_fields(frontmatter, folder_name, errors):
    """The Agent Skills spec's own rules. Returns the metadata dict (maybe empty)."""
    name = frontmatter.get("name")
    if not isinstance(name, str) or not name:
        errors.append("frontmatter needs a 'name' (the folder name)")
    elif name != folder_name:
        errors.append(f"name {name!r} must match the folder name {folder_name!r}")

    description = frontmatter.get("description")
    if not isinstance(description, str) or not description.strip():
        errors.append("frontmatter needs a non-empty 'description'")
    elif len(description) > MAX_DESCRIPTION_LENGTH:
        errors.append(f"description is longer than {MAX_DESCRIPTION_LENGTH} characters")

    for key in ("license", "allowed-tools"):
        if key in frontmatter and not isinstance(frontmatter[key], str):
            errors.append(f"{key!r} must be a string")
    if "compatibility" in frontmatter:
        value = frontmatter["compatibility"]
        if not isinstance(value, str) or not 1 <= len(value) <= MAX_COMPATIBILITY_LENGTH:
            errors.append(f"'compatibility' must be 1-{MAX_COMPATIBILITY_LENGTH} characters")

    metadata = frontmatter.get("metadata") or {}
    if not isinstance(metadata, dict):
        errors.append("'metadata' must be a mapping of string keys to string values")
        return {}
    for key, value in metadata.items():
        if key in (ROLES, SCRIPTS, TEMPLATE, REFERENCES) and value is None:
            continue  # "assigned_roles:" with nothing after it means empty
        if not isinstance(key, str) or not isinstance(value, str):
            errors.append(
                f"metadata {key!r} must be a string value (quote it, e.g. version: \"1.0\")"
            )
    return metadata


def inspect_skill(folder, word_limit=None, templates_dir=TEMPLATES_DIR, references_dir=REFERENCES_DIR):
    """Read and check one skill folder. Never raises for a bad skill."""
    folder = Path(folder)
    found = Inspection(name=folder.name)
    if problem := name_problem(folder.name):
        found.errors.append(problem)
    md = folder / SKILL_FILE
    if not md.is_file():
        found.errors.append(f"{SKILL_FILE} not found")
        return found
    try:
        frontmatter, body = parse(md.read_text(encoding="utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        found.errors.append(f"{SKILL_FILE}: {exc}")
        return found

    metadata = _check_spec_fields(frontmatter, folder.name, found.errors)
    found.description = frontmatter.get("description") or ""
    found.body = body
    if not body:
        found.errors.append("skill body is empty")
    limit = word_limit or max_words()
    if (words := len(body.split())) > limit:
        found.errors.append(f"body has {words} words; the limit is {limit} ({MAX_WORDS_ENV})")

    def harness_value(key):
        value = metadata.get(key, "")
        return value if isinstance(value, str) else ""  # non-strings already reported

    roles, problem = parse_list(harness_value(ROLES))
    if problem:
        found.errors.append(f"{ROLES}: {problem}")
    for role in roles:
        if role_problem := name_problem(role, kind="role"):
            found.errors.append(f"{ROLES}: {role_problem}")
    found.assigned_roles = roles

    script_names, problem = parse_list(harness_value(SCRIPTS))
    if problem:
        found.errors.append(f"{SCRIPTS}: {problem}")
    scripts, missing = [], []
    for name in script_names:
        if not SCRIPT_RE.match(name):
            found.errors.append(
                f"{SCRIPTS}: {name!r} must be a Python module name "
                "(lowercase, digits, underscores), without '.py'"
            )
            continue
        path = folder / SCRIPTS_DIR / f"{name}.py"
        if reason := script_problem(path):
            missing.append((name, reason))
        else:
            scripts.append((name, path))
    found.scripts, found.missing_scripts = tuple(scripts), tuple(missing)

    template = harness_value(TEMPLATE)
    if "," in template:
        found.errors.append(f"{TEMPLATE}: {template!r} must name one template folder only")
    elif template:
        if problem := name_problem(template, kind="template"):
            found.errors.append(f"{TEMPLATE}: {problem}")
        else:
            found.template = template
            found.templates, found.missing_template = find_templates(template, templates_dir)

    ref_ids, problem = parse_list(harness_value(REFERENCES))
    if problem:
        found.errors.append(f"{REFERENCES}: {problem}")
    source = LocalReferences(references_dir)
    names, missing = set(), []
    for ref_id in ref_ids:
        covered = source.list([ref_id])
        if covered:
            names.update(covered)
        else:
            missing.append(ref_id)
    found.references, found.missing_references = tuple(sorted(names)), tuple(missing)
    return found


def check(root=SKILLS_DIR, templates_dir=TEMPLATES_DIR, references_dir=REFERENCES_DIR):
    """Every problem under root, as '<skill>: <problem>' lines. Unavailable scripts,
    templates and references count as problems here, so CI catches them."""
    limit = max_words()
    problems = []
    for folder in skill_dirs(root):
        found = inspect_skill(folder, limit, templates_dir, references_dir)
        problems += [f"{found.name}: {e}" for e in found.errors]
        problems += [
            f"{found.name}: reference {ref_id!r} not found under docs/reference/"
            for ref_id in found.missing_references
        ]
        problems += [
            f"{found.name}: assigned script {name!r} is not available ({reason})"
            for name, reason in found.missing_scripts
        ]
        if found.missing_template:
            problems.append(
                f"{found.name}: template {found.template!r} is not available "
                f"({found.missing_template})"
            )
    return problems
