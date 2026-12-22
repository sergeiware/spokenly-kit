# Typing into a Windows VM from a Mac

All dictation runs on the Mac. `src/spokenly_kit/assets/vm_type.sh` types the result into Windows App as
keystrokes, on one line, so it never presses Enter. You press Enter yourself.

## Before turning anything on

Check the organisation's policy for each item. If a policy forbids one, stop.

- [ ] Third-party dictation software may be installed.
- [ ] Microphone use for local speech to text is allowed.
- [ ] Accessibility permission may be granted to Spokenly.
- [ ] Scripted keystrokes into the VM are allowed.

## Install

- [ ] Install the direct-download Spokenly Mac build from spokenly.app.
- [ ] Pick a local speech model (Parakeet v3) and download it.
- [ ] Turn off cloud models, AI Instructions, settings sync and the MCP server.
- [ ] Grant Microphone, then Accessibility, when macOS asks. If Accessibility is
      greyed out, device management blocks it: stop and record that.

## Mode

- [ ] Spokenly > Modes > add `Windows VM`.
- [ ] Activate by app: Windows App.
- [ ] Speech model: the local one. AI processing: off.
- [ ] After-AI Bash Script: paste the whole of `vm_type.sh`.
- [ ] Skill triggers: add only the `slash <name>` rules you need, under
      Word Replacements. Add only the words you need on a managed machine.

## Test

- [ ] Test Script with two lines of text: the output is one line. Nothing is
      typed, because Windows App is not in front.
- [ ] In the VM, open an empty terminal prompt and dictate a short sentence.
      It appears once and is not submitted.
- [ ] Dictate a long paragraph. No characters are dropped or repeated.
- [ ] Dictate `slash next`. The prompt shows `/next`.
- [ ] Allow the macOS prompt for Spokenly to control System Events.

## If typing is unreliable

| Symptom | Change in the script |
| --- | --- |
| Characters dropped or out of order | `chunk=10`, `pause=0.1` |
| First characters missing | raise `sleep 0.15` to `sleep 0.4` |
| Text appears twice | check that `output_mode=history_only` is still there |
| Wrong punctuation | set the same keyboard layout on the Mac and in the VM |

Spokenly also has its own Windows App paste handling (`Simulate Keystrokes`).
Whether it types the text or only sends the paste shortcut is untested.

## Record

- [ ] Note what policy allows, what was blocked and any value you changed.
      No work data.
