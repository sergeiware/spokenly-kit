# spokenly-kit

Unofficial tooling for the [Spokenly](https://spokenly.app) dictation app. Not
affiliated with Spokenly. macOS, with optional forwarding from Linux hosts.

- Adds a spoken trigger for every installed coding-agent skill, and keeps them
  current as skills change.
- Creates modes from a config file, each with its own replacements.
- Picks the skill prefix from the client named in the focused iTerm2 pane.
- Imports Superwhisper replacements.
- Lets a Linux host manage replacements on your Mac over a locked-down ssh key.

## Install

    uv tool install .

Turn on the CLI in Spokenly > Settings > Privacy & Updates > Install CLI.

## Use

| Task | Command |
| --- | --- |
| Add triggers for new skills | `spokenly-kit add-skills` |
| Also rewrite the modes (restarts Spokenly) | `spokenly-kit write-modes` |
| Add triggers by itself when skills change | `spokenly-kit watch-skills` |
| Find skills or modes that are missing | `spokenly-kit verify-setup` |
| Name terminal panes after the client | `spokenly-kit title-panes -s ~/.zshrc` |
| Import Superwhisper replacements (dry run) | `spokenly-kit migrate-superwhisper` |
| Give a Linux host `spokenly` | `spokenly-kit install-remote -H HOST -d USER@MAC` |

`write-modes` saves a copy of Spokenly's preferences in your home folder first.

## Configure

Put overrides in `~/.config/spokenly-kit/config.json` (or `-c FILE`). A key there
replaces the packaged value in `assets/default_config.json`.

    {
      "bare_phrases": true,
      "renamed": {"next one": "/next"},
      "modes": [
        {"name": "Notes", "title": "", "apps": ["com.apple.Notes"],
         "replacements": {"my sig": "Thanks,\nSam"}}
      ]
    }

`bare_phrases` also triggers hyphenated skills from their plain words, so list
everyday phrases in `bare_phrase_excludes`. Spokenly's replacements and
vocabulary are global; per-mode `replacements` are applied by the mode's
Before-AI script, and there is no per-mode speech vocabulary.

`install-remote -a` limits the host's key to `remote_gate.allowed_commands`, from the
addresses in `ssh_allowed_from`. It needs passwordless `sudo` on that host.

Typing into a Windows VM: see [docs/windows-vm.md](docs/windows-vm.md).
