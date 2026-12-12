"""Theme data for scripts/terminal-theme.sh, which opens terminals in the repo
straight into QA Harness.

    python -m harness.terminal codes   # escape codes: theme background, text and cursor colours
    python -m harness.terminal frame   # codes plus the first loading frame, for the hook's cache
    python -m harness.terminal reset   # escape codes that restore the terminal's own colours

`frame` prints five lines: the codes, then width and styled text of the
"Loading QA Harness..." line, then width and styled text of the detail line.
The hook caches them so it can draw the loading screen the instant a terminal
opens, before Python has started; qa_harness's animated screen then takes over
in the same place.

The theme is chosen as for qa_harness: QA_HARNESS_THEME (also from the repo's
.env), then the user's theme file, on top of deep-blue.
"""

import sys

from dotenv import find_dotenv, load_dotenv

from harness import theme as themes
from harness import ui


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    mode = argv[0] if argv else "codes"
    if mode == "reset":
        sys.stdout.write(ui.RESET_TERMINAL)
        return 0
    if mode not in {"codes", "frame"}:
        print(f"usage: python -m harness.terminal [codes|frame|reset], not {mode!r}", file=sys.stderr)
        return 2
    load_dotenv(find_dotenv(usecwd=True))  # QA_HARNESS_THEME may be in .env
    theme = themes.load(warn=lambda message: print(f"[theme] {message}", file=sys.stderr))
    codes = ui.terminal_codes(theme)
    if mode == "codes":
        sys.stdout.write(codes)
        return 0
    lines = [codes]
    for width, text in ui.loading_lines(theme):
        lines += [str(width), text]
    sys.stdout.write("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
