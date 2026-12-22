# shellcheck shell=bash
_spokenly_title() {
    if [ -n "${TMUX:-}" ]; then
        tmux select-pane -T "$1" 2>/dev/null
    fi
    printf '\033]0;%s\007' "$1"
}
gemini() {
    _spokenly_title gemini
    if [ -n "${TMUX:-}" ]; then
        tmux set-option set-titles on 2>/dev/null
    fi
    command gemini "$@"
}
claude() { _spokenly_title claude; command claude "$@"; }
codex() { _spokenly_title codex; command codex "$@"; }
pi() { _spokenly_title pi; command pi "$@"; }
