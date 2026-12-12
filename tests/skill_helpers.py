"""Build skill folders on disk for tests (Agent Skills format: <name>/SKILL.md)."""

HARNESS_KEYS = ("assigned_roles", "assigned_scripts", "template", "references")  # go under metadata:


def make_skill(
    root, name, body="Do the thing.", scripts=None, md_name="SKILL.md", name_field="", **fields
):
    """Create root/<name>/SKILL.md, plus scripts/<file>.py.

    Frontmatter fields are keyword arguments. The frontmatter `name` is the folder
    name unless `name_field` is given (None leaves it out); `description` defaults
    to a valid one (None leaves it out). assigned_roles,
    assigned_scripts and template are written under `metadata:`. Use `extra` for
    raw frontmatter lines (e.g. license). `scripts` maps a script name (without
    .py) to its source.
    """
    fields = {"name": name if name_field == "" else name_field, **fields}
    fields.setdefault("description", f"What {name} does")
    extra = fields.pop("extra", [])
    folder = root / name
    folder.mkdir(parents=True)
    lines = ["---"]
    lines += [f"{k}: {v}".rstrip() for k, v in fields.items() if k not in HARNESS_KEYS and v is not None]
    metadata = [f"  {k}: {v}".rstrip() for k, v in fields.items() if k in HARNESS_KEYS and v is not None]
    if metadata:
        lines += ["metadata:", *metadata]
    lines += [*extra, "---", body]
    (folder / md_name).write_text("\n".join(lines) + "\n", encoding="utf-8")
    if scripts:
        (folder / "scripts").mkdir()
        for script, source in scripts.items():
            (folder / "scripts" / f"{script}.py").write_text(source, encoding="utf-8")
    return folder
