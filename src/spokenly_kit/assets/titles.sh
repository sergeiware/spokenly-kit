# shellcheck shell=bash
_spokenly_title() {
    if [ -n "${TMUX:-}" ]; then
        tmux set-option set-titles on 2>/dev/null
        tmux set-option set-titles-string '#{session_name}' 2>/dev/null
        tmux select-pane -T "$1" 2>/dev/null
    fi
    printf '\033]0;%s\007' "$1"
}
claude() { _spokenly_title claude; command claude "$@"; }
codex() { _spokenly_title codex; command codex "$@"; }
gemini() { _spokenly_title gemini; command gemini "$@"; }
agy() { _spokenly_title agy; command agy "$@"; }
pi() { _spokenly_title pi; command pi "$@"; }
