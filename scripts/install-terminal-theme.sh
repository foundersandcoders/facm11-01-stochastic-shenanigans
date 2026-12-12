#!/usr/bin/env bash
# Make every new terminal opened inside this repo use the QA Harness theme, in
# any terminal app, by adding one marked block to ~/.bashrc (a backup is kept
# as ~/.bashrc.qa-harness.bak). Run it again from another checkout to point
# there instead; `--remove` takes the block out.
set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
rc="${HOME}/.bashrc"
start="# >>> qa-harness terminal theme >>>"
end="# <<< qa-harness terminal theme <<<"

touch "$rc"
cp "$rc" "$rc.qa-harness.bak"
kept="$(awk -v s="$start" -v e="$end" '$0==s{skip=1} !skip{print} $0==e{skip=0}' "$rc")"

if [ "${1:-}" = "--remove" ]; then
    printf '%s\n' "$kept" > "$rc"
    echo "Removed the QA Harness terminal theme from $rc (new terminals use your normal colours)."
    exit 0
fi

{
    printf '%s\n' "$kept"
    printf '%s\n' "$start"
    printf '[ -f "%s/terminal-theme.sh" ] && . "%s/terminal-theme.sh"\n' "$script_dir" "$script_dir"
    printf '%s\n' "$end"
} > "$rc"
echo "Installed: new terminals opened inside $(cd "$script_dir/.." && pwd | sed 's#/.claude/worktrees/.*##') use the QA Harness theme."
echo "Open a new terminal to see it. Undo with: $script_dir/install-terminal-theme.sh --remove"
