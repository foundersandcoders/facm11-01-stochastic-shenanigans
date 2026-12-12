"""Re-download the reference documents listed in docs/reference/sources.yaml.

    uv run python scripts/fetch_references.py            # every source
    uv run python scripts/fetch_references.py gherkin    # some sources, by id

Each source is stored one of two ways (its `stored` field):

- full:  openly licensed (MIT, CC0, CC BY-SA). The original goes to
         docs/reference/_originals/<id>/, and a Markdown copy to docs/reference/<id>/,
         split at headings (`split: true`) so the agent loads one topic at a time.
- notes: all rights reserved, or extracts only, so not copied into this public repo.
         The files under docs/reference/<id>/ are our own short notes with a link.
         The script doesn't download these (most sites refuse scripts, and their
         pages change on every load); it lists them so someone re-reads them by hand.

The script rewrites sources.yaml with `retrieved` and `sha256` for the full sources;
run `git diff` to see what changed. Needs the network; the harness never runs it.
"""

import argparse
import datetime
import hashlib
import re
import shutil
import sys
import urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1] / "docs" / "reference"
SOURCES = ROOT / "sources.yaml"
HEADER = (
    "# Reference documents: one entry per source. See docs/reference/README.md.\n"
    "# `retrieved` and `sha256` are written by scripts/fetch_references.py.\n"
)
NOTE_RE = re.compile(r'\{\{%\s*note\s+"([^"]*)"\s*%\}\}(.*?)\{\{%\s*/note\s*%\}\}', re.DOTALL)
SHORTCODE_RE = re.compile(r"\{\{[%<].*?[%>]\}\}")
HEADING_RE = re.compile(r"^(#{1,2}) +(.+?) *#*$")
FENCE_RE = re.compile(r"^\s*(```|~~~)")


def download(url):
    request = urllib.request.Request(url, headers={"User-Agent": "qa-harness-fetch-references"})
    with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310 (https URLs from sources.yaml)
        return response.read()


def slug(text):
    words = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return words or "section"


def clean_markdown(text):
    """Hugo front matter becomes a title heading; note shortcodes become quotes."""
    title = ""
    if text.startswith("---\n"):
        end = text.find("\n---", 4)
        if end != -1:
            front = yaml.safe_load(text[4:end]) or {}
            title = front.get("title", "") if isinstance(front, dict) else ""
            text = text[end + 4 :].lstrip("\n")
    text = NOTE_RE.sub(lambda m: f"> **{m.group(1)}:** {' '.join(m.group(2).split())}", text)
    text = SHORTCODE_RE.sub("", text)
    return (f"# {title}\n\n{text}" if title else text).rstrip() + "\n"


def split_sections(text):
    """[(slug, markdown)] split at level 1-2 headings outside code blocks.

    The text before the first heading is "index". A heading with no body of its
    own (e.g. "# Keywords" right before "## Feature") stays with the next one.
    """
    sections, current, name, in_code = [], [], "index", False
    for line in text.splitlines():
        if FENCE_RE.match(line):
            in_code = not in_code
        heading = None if in_code else HEADING_RE.match(line)
        if heading:
            if any(row.strip() and not HEADING_RE.match(row) for row in current):
                sections.append((name, "\n".join(current).strip() + "\n"))
                current = []
            name = slug(heading.group(2))
        current.append(line)
    if any(row.strip() for row in current):
        sections.append((name, "\n".join(current).strip() + "\n"))
    seen = {}
    unique = []
    for section, body in sections:  # two headings with the same text get -2, -3...
        seen[section] = seen.get(section, 0) + 1
        unique.append((section if seen[section] == 1 else f"{section}-{seen[section]}", body))
    return unique


def store_full(source, file, data):
    original = ROOT / "_originals" / source["id"] / file["save_as"]
    original.parent.mkdir(parents=True, exist_ok=True)
    original.write_bytes(data)
    target = ROOT / source["id"]
    target.mkdir(parents=True, exist_ok=True)
    text = data.decode("utf-8")
    if not file["save_as"].endswith(".md"):  # plain text (e.g. blns.txt): copied as is
        (target / file["save_as"]).write_text(text, encoding="utf-8")
        return
    text = clean_markdown(text)
    if file.get("split"):
        for name, body in split_sections(text):
            (target / f"{name}.md").write_text(body, encoding="utf-8")
    else:
        (target / file["save_as"]).write_text(text, encoding="utf-8")


def fetch(source, today):
    if source["stored"] != "full":
        return False
    for folder in (ROOT / source["id"], ROOT / "_originals" / source["id"]):
        shutil.rmtree(folder, ignore_errors=True)  # headings may have changed since last time
    for file in source["files"]:
        data = download(file["url"])
        file["sha256"] = hashlib.sha256(data).hexdigest()
        store_full(source, file, data)
    source["retrieved"] = today
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ids", nargs="*", help="source ids (default: all)")
    args = parser.parse_args(argv)
    sources = yaml.safe_load(SOURCES.read_text(encoding="utf-8"))
    unknown = set(args.ids) - {s["id"] for s in sources}
    if unknown:
        print(f"unknown source id(s): {', '.join(sorted(unknown))}", file=sys.stderr)
        return 1
    today = datetime.date.today().isoformat()
    failed = []
    for source in sources:
        if args.ids and source["id"] not in args.ids:
            continue
        try:
            if fetch(source, today):
                print(f"{source['id']}: ok")
            else:
                print(f"{source['id']}: notes only; re-read {source['url']} and update them by hand")
        except Exception as exc:  # keep going; report every failure at the end
            failed.append(source["id"])
            print(f"{source['id']}: failed ({exc})", file=sys.stderr)
    SOURCES.write_text(HEADER + yaml.safe_dump(sources, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
