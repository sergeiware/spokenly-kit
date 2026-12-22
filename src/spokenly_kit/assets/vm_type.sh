#!/bin/bash
target="com.microsoft.rdc.macos"
chunk=40
pause=0.03

text=$(cat | LC_ALL=C tr '\r\n\t' '   ' | LC_ALL=C tr -d '\000-\037\177')
text=${text//’/\'}
text=${text//‘/\'}
text=${text//“/\"}
text=${text//”/\"}
text=${text//—/-}
text=${text//–/-}
text=${text//…/...}
printf '%s' "$text"

front=$(osascript -e 'tell application "System Events" to get bundle identifier of first application process whose frontmost is true')
[ "$front" = "$target" ] && [ -n "$text" ] || exit 0

printf 'output_mode=history_only\n' >>"$SPOKENLY_CONTROL_FILE"
sleep 0.15
osascript - "$text" "$target" "$chunk" "$pause" >/dev/null <<'APPLESCRIPT' || { echo "Typing into Windows App failed; the text is in Spokenly history" >&2; exit 1; }
on run argv
    set body to item 1 of argv
    set wanted to item 2 of argv
    set size_ to (item 3 of argv) as integer
    set gap to (item 4 of argv) as real
    set total to length of body
    set start_ to 1
    repeat while start_ is less than or equal to total
        set stop_ to start_ + size_ - 1
        if stop_ > total then set stop_ to total
        tell application "System Events"
            if bundle identifier of first application process whose frontmost is true is not wanted then error "focus moved"
            keystroke (text start_ thru stop_ of body)
        end tell
        delay gap
        set start_ to stop_ + 1
    end repeat
end run
APPLESCRIPT
