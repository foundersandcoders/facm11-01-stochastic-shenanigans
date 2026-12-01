"""Check that every skill follows the convention (see convention.py):

    python -m harness.skills.validate [skills_dir]

Prints one line per problem and exits 1 if there are any, 0 otherwise.
Unavailable assigned tools count as problems here, so CI catches them.
"""

import sys
from pathlib import Path

from harness.skills.convention import SKILLS_DIR, check, skill_dirs


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    root = Path(args[0]) if args else SKILLS_DIR
    if not root.is_dir():
        print(f"{root}: not a directory", file=sys.stderr)
        return 1
    problems = check(root)
    for problem in problems:
        print(problem)
    if problems:
        return 1
    print(f"OK: {len(skill_dirs(root))} skill(s) valid in {root}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
