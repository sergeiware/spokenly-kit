# spokenly-kit

Unofficial tooling for the [Spokenly](https://spokenly.app) dictation app. Not
affiliated with Spokenly. macOS, with optional forwarding from Linux hosts.

- Compiles one JSON source dictionary (+ optional private overlay + installed
  agent skills) into per-client skill syntax (`/` for Claude, `$` for Codex,
  `@` for Gemini/Antigravity/ChatGPT, none in Normal/default dictation).
- Keeps global Spokenly replacements clean (zero skill triggers in Normal mode)
  while applying per-client skill syntax inside each mode's Before-AI script.
- Switches automatically by focused app, browser URL, or iTerm2 pane title
  (`c-*`, `cx-*`, `g-*`, `p-*`), falling back to Normal mode for plain shells.
- Syncs safely with pre-write backups, one-command restore, and automatic
  import of replacements added inside the Spokenly app.
- Imports Superwhisper replacements and optionally forwards `spokenly` CLI
  commands from Linux hosts over a locked-down SSH key.

## Install

```sh
uv tool install .
```

Turn on the CLI in Spokenly > Settings > Privacy & Updates > Install CLI.

## Single-source workflow

| Task | Command |
| --- | --- |
| Compile source dictionary + overlay + skills | `spokenly-kit build --source path/to/dictionary.json` |
| Add a replacement or skill alias to the source | `spokenly-kit add --source path/to/dictionary.json "heard" "right"` |
| Classify every live Spokenly replacement | `spokenly-kit audit-live --source path/to/dictionary.json` |
| Dry-run sync of replacements and modes | `spokenly-kit sync --source path/to/dictionary.json --modes` |
| Apply sync, import app-added entries, and back up | `spokenly-kit sync --source path/to/dictionary.json --apply --modes --import-app-entries` |
| Restore Spokenly preferences from a backup | `spokenly-kit restore /path/to/backup-dir` |
| Install LaunchAgent watcher for source & skills | `spokenly-kit watch --source path/to/dictionary.json` |

Every `--apply` write saves a timestamped backup (`app.spokenly.plist` and
`replacements.json`) and prints the exact `spokenly-kit restore <dir>` command.
Passing `--import-app-entries` folds any replacement you added directly in the
Spokenly app back into your source dictionary instead of overwriting it.

## Legacy / helper commands

| Task | Command |
| --- | --- |
| Name terminal panes after the client | `spokenly-kit title-panes -s ~/.zshrc` |
| Import Superwhisper replacements (dry run) | `spokenly-kit migrate-superwhisper` |
| Give a Linux host `spokenly` | `spokenly-kit install-remote -H HOST -d USER@MAC` |
| Verify installed skills and modes | `spokenly-kit verify-setup` |

## Configure

A single-source `dictionary.json` defines:

- `core_replacements`: non-skill replacements shared across every mode.
- `private_overlay`: optional path to a local private JSON overlay (e.g.
  personal emails or private project names) merged at build time.
- `skill_aliases` and `bare_phrase_excludes`: spoken aliases for skills and
  everyday phrases excluded from bare-word skill matching.
- `clients`: per-client skill prefix (`"/"`, `"$"`, `"@"`, or `null`),
  app bundle IDs, website URLs, and terminal title prefixes.

For legacy `add-skills` / `write-modes`, put overrides in
`~/.config/spokenly-kit/config.json` (or `-c FILE`) to replace packaged values
in `assets/default_config.json`.

`install-remote -a` limits the host's key to `remote_gate.allowed_commands`,
from the addresses in `ssh_allowed_from`. It needs passwordless `sudo` on that
host.

Typing into a Windows VM: see [docs/windows-vm.md](docs/windows-vm.md).
