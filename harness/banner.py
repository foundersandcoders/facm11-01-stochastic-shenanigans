"""Startup header: the persona's pixel art in a box next to its name and the model.

The art is harness/personas/<name>/avatar.txt: a legend of `X = #rrggbb` lines,
then a grid of those letters ("." is see-through). Two pixel rows share one
line of text, drawn with half-block characters (top pixel as the foreground of
"▀", bottom pixel as the background).
"""

import os
import re
import shutil
from pathlib import Path

RESET = "\x1b[0m"
BOLD = "\x1b[1m"
DIM = "\x1b[2m"
_LEGEND = re.compile(r"^(\w+)\s*=\s*#([0-9a-fA-F]{6})$")


def load_avatar(path):
    """Return (rows, colours): rows of letters, and letter -> (r, g, b)."""
    rows, colours = [], {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        match = _LEGEND.match(line)
        if match:
            name, hex_ = match.groups()
            colours[name] = tuple(int(hex_[i : i + 2], 16) for i in (0, 2, 4))
        else:
            rows.append(line)
    if len(rows) % 2:
        rows.append("." * len(rows[-1]))
    return rows, colours


def _truecolor():
    return os.environ.get("COLORTERM", "").lower() in ("truecolor", "24bit")


def _sgr(rgb, background=False):
    """ANSI colour code: 24-bit when the terminal says so, else the 256 palette."""
    base = 48 if background else 38
    if _truecolor():
        return f"\x1b[{base};2;{rgb[0]};{rgb[1]};{rgb[2]}m"
    r, g, b = (round(c / 255 * 5) for c in rgb)
    return f"\x1b[{base};5;{16 + 36 * r + 6 * g + b}m"


def render_art(rows, colours):
    """Lines of text, half the height of `rows`, each as wide as the art."""
    width = max(len(r) for r in rows)
    rows = [r.ljust(width, ".") for r in rows]
    lines = []
    for top_row, bottom_row in zip(rows[::2], rows[1::2]):
        out = []
        for top, bottom in zip(top_row, bottom_row):
            top, bottom = colours.get(top), colours.get(bottom)
            if top and bottom:
                out.append(f"{_sgr(top)}{_sgr(bottom, background=True)}▀{RESET}")
            elif top:
                out.append(f"{_sgr(top)}▀{RESET}")
            elif bottom:
                out.append(f"{_sgr(bottom)}▄{RESET}")
            else:
                out.append(" ")
        lines.append("".join(out))
    return lines, width


def header(avatar_path, title, persona_label, model, cwd):
    """The boxed header as one string, ready to print."""
    rows, colours = load_avatar(avatar_path)
    art, art_width = render_art(rows, colours)
    accent = _sgr(colours["accent"]) if "accent" in colours else BOLD

    # (plain text for measuring, styled text for printing)
    text = [
        (title, f"{BOLD}{title}{RESET}"),
        (persona_label, f"{accent}{BOLD}{persona_label}{RESET}"),
        (model, f"{DIM}{model}{RESET}"),
        (cwd, f"{DIM}{cwd}{RESET}"),
    ]
    text += [("", "")] * (len(art) - len(text))
    art += [" " * art_width] * (len(text) - len(art))

    # Fit the terminal: shorten the longest lines (the cwd, usually) from the left.
    room = shutil.get_terminal_size().columns - art_width - 7
    room = max(room, 10)
    for i, (plain, styled) in enumerate(text):
        if len(plain) > room:
            short = "…" + plain[-(room - 1) :]
            text[i] = (short, styled.replace(plain, short))

    inner = art_width + 3 + max(len(plain) for plain, _ in text)
    lines = [f"{DIM}╭{'─' * (inner + 2)}╮{RESET}"]
    for picture, (plain, styled) in zip(art, text):
        pad = " " * (inner - art_width - 3 - len(plain))
        lines.append(f"{DIM}│{RESET} {picture}   {styled}{pad} {DIM}│{RESET}")
    lines.append(f"{DIM}╰{'─' * (inner + 2)}╯{RESET}")
    return "\n".join(lines)
