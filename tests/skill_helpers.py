"""Build skill folders on disk for tests."""


def make_skill(root, name, body="Do the thing.", tools=None, md_name=None, **header):
    """Create root/<name>/<md_name or name>.md with a header, plus tools/<file>.py.

    Header fields are passed as keyword arguments (description defaults to a
    valid one; pass description=None to leave it out). `tools` maps a script name
    (without .py) to its source.
    """
    header.setdefault("description", f"What {name} does")
    folder = root / name
    folder.mkdir(parents=True)
    lines = ["---"]
    lines += [f"{key}: {value}".rstrip() for key, value in header.items() if value is not None]
    lines += ["---", body]
    (folder / f"{md_name or name}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    if tools:
        (folder / "tools").mkdir()
        for tool, source in tools.items():
            (folder / "tools" / f"{tool}.py").write_text(source, encoding="utf-8")
    return folder
