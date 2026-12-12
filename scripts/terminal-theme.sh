# Open every interactive bash terminal inside this repo straight into QA Harness,
# in any terminal app (Cursor, VS Code, Windows Terminal over SSH, ...):
#   1. instantly: the theme's window colours (cream by default), centred "Loading QA Harness..."
#   2. qa_harness starts behind it (tools connect; at least 2 s from opening),
#      then shows the persona picker
#   3. after /exit or Ctrl-D you're at a normal prompt in the terminal's own
#      colours (the theme isn't put back at later prompts)
#   4. typing `qa_harness` again starts it the same way (cleared, loading
#      screen, role picker), using this checkout's harness
#
# Installed into ~/.bashrc by scripts/install-terminal-theme.sh.
# Colours only, no qa_harness:  QA_HARNESS_AUTOSTART=off
# Nothing at all:               QA_HARNESS_TERMINAL_THEME=off
# Colours and wording:          your theme (docs/cli-styling.md)

case $- in *i*) ;; *) return 0 ;; esac   # interactive shells only (never scripts or agents)
[ -t 0 ] && [ -t 1 ] || return 0
[ "${QA_HARNESS_TERMINAL_THEME:-on}" = off ] && return 0
[ "${TERM:-}" = dumb ] && return 0
[ -n "${_qa_theme_checkout:-}" ] && return 0   # already set up in this shell

_qa_theme_checkout="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
_qa_theme_root="${_qa_theme_checkout%%/.claude/worktrees/*}"   # worktrees count as inside the repo
_qa_theme_cache="${XDG_CACHE_HOME:-$HOME/.cache}/qa_harness/terminal-frame-$(printf '%s' "$_qa_theme_checkout" | cksum | cut -d' ' -f1)"
_qa_theme_codes=""
_qa_theme_started=0
_qa_theme_on=0

_qa_theme_run() {   # run a command from this checkout's environment, from the current folder
    if [ -x "$_qa_theme_checkout/.venv/bin/$1" ]; then
        "$_qa_theme_checkout/.venv/bin/$@"
    elif command -v uv >/dev/null 2>&1; then
        uv run --quiet --project "$_qa_theme_checkout" "$@"
    fi
}

_qa_theme_refresh_cache() {   # colours + first loading frame, from the theme (takes ~0.5 s)
    mkdir -p "${_qa_theme_cache%/*}"
    (cd "$_qa_theme_checkout" && _qa_theme_run python -m harness.terminal frame) > "$_qa_theme_cache.tmp" 2>/dev/null \
        && mv "$_qa_theme_cache.tmp" "$_qa_theme_cache"
}

_qa_theme_draw_frame() {   # $1 width/text pairs from the cache: centred like qa_harness's own screen
    local rows cols w1="$1" l1="$2" w2="$3" l2="$4" block top
    read -r rows cols < <(stty size 2>/dev/null) || { rows=${LINES:-24}; cols=${COLUMNS:-80}; }
    block=$(( w1 > w2 ? w1 : w2 ))
    top=$(( (rows - 3) / 2 + 1 ))
    printf '\033[?1049h\033[?25l\033[2J'   # alternate screen, hide cursor, clear (in the new colours)
    printf '\033[%d;%dH%s' "$top" $(( (cols - block) / 2 + (block - w1) / 2 + 1 )) "$l1"
    printf '\033[%d;%dH%s' $(( top + 2 )) $(( (cols - block) / 2 + (block - w2) / 2 + 1 )) "$l2"
}

_qa_theme_launch() {   # clear everything, loading screen at once, then qa_harness (picker)
    local since frame=() codes=""
    since="$(date +%s.%N)"
    [ -s "$_qa_theme_cache" ] || _qa_theme_refresh_cache   # first time ever: build it
    [ -s "$_qa_theme_cache" ] && mapfile -t frame < "$_qa_theme_cache"
    [ -z "${NO_COLOR:-}" ] && codes="${frame[0]:-}"
    printf '%s' "$codes"
    printf '\033[H\033[2J\033[3J'   # clear the screen and the scrollback
    if [ "${#frame[@]}" -ge 5 ] && [ -z "${NO_COLOR:-}" ]; then
        _qa_theme_draw_frame "${frame[1]}" "${frame[2]}" "${frame[3]}" "${frame[4]}"
        QA_HARNESS_LOADING_SINCE="$since" _qa_theme_run qa_harness
    else
        _qa_theme_run qa_harness
    fi
    local status=$?
    printf '\033[?1049l\033[?25h'   # make sure we're back on the main screen
    # Leaving QA Harness gives the terminal its own colours back, and they stay
    # (qa_harness resets them too; this covers a crash or kill). Colours-only
    # terminals (QA_HARNESS_AUTOSTART=off) never get here, so they stay themed.
    [ -n "$codes" ] && printf '\033]110\007\033]111\007\033]112\007'
    _qa_theme_codes=""
    _qa_theme_on=0
    _qa_theme_refresh_cache   # pick up theme changes for next time
    return $status
}

# Typing `qa_harness` in these terminals runs this checkout's harness. On its own
# it starts like a new terminal (cleared, loading screen, then the role picker);
# with arguments (e.g. `qa_harness dev -p "..."`) it just runs them.
qa_harness() {
    if [ "$#" -eq 0 ]; then
        _qa_theme_launch
    else
        _qa_theme_run qa_harness "$@"
    fi
}

_qa_theme_prompt() {
    case "$PWD/" in
        "$_qa_theme_root"/*)
            if [ "$_qa_theme_started" = 0 ]; then   # first prompt inside the repo
                _qa_theme_started=1
                if [ "${QA_HARNESS_AUTOSTART:-on}" != off ]; then
                    _qa_theme_launch
                else
                    [ -s "$_qa_theme_cache" ] || _qa_theme_refresh_cache
                    [ -z "${NO_COLOR:-}" ] && [ -s "$_qa_theme_cache" ] && _qa_theme_codes="$(head -n 1 "$_qa_theme_cache")"
                fi
            fi
            # Colours-only terminals (QA_HARNESS_AUTOSTART=off): keep the theme at every prompt.
            if [ -n "$_qa_theme_codes" ]; then
                printf '%s' "$_qa_theme_codes"
                _qa_theme_on=1
            fi
            ;;
        *)
            if [ "$_qa_theme_on" = 1 ]; then
                printf '\033]110\007\033]111\007\033]112\007'
                _qa_theme_on=0
            fi
            ;;
    esac
}

PROMPT_COMMAND="_qa_theme_prompt${PROMPT_COMMAND:+;$PROMPT_COMMAND}"
