"""Spokenly Before-AI script: per-mode replacements and the skill prefix of the focused pane.

Reads the transcript on stdin and writes it to stdout. A `/skill` token becomes
`<prefix>skill` when the focused iTerm2 pane title names a client that uses that
prefix. Only names of installed skills are rewritten, so paths such as /tmp are
kept. A failure leaves the text unchanged, because Spokenly inserts nothing on
empty output and raises an alert on stderr.
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path

from . import config as config_module

TITLE_SCRIPT = (
    'tell application id "com.googlecode.iterm2" '
    "to get name of current session of current tab of current window"
)


def skill_names(config):
    names = set(config.get("extra_skills", []))
    for directory in config.get("skill_dirs", []):
        root = Path(directory).expanduser()
        if root.is_dir():
            names.update(p.name for p in root.iterdir() if (p / "SKILL.md").is_file())
    return names


def prefix_for(title, config):
    for rule in config.get("prefix_rules", []):
        for word in rule["title_words"]:
            if re.search(rf"(?<![\w-]){re.escape(word)}(?![\w-])", title, re.IGNORECASE):
                return rule["prefix"]
    return config.get("default_prefix", "/")


def rewrite(text, prefix, names):
    def swap(match):
        return prefix + match.group(1) if match.group(1) in names else match.group(0)

    return re.sub(r"(?<!\S)/([A-Za-z0-9][\w:-]*)(?![\w:/-])", swap, text)


def expand(text, replacements):
    for phrase, value in replacements.items():
        pattern = rf"(?<!\w){re.escape(phrase)}(?!\w)"
        text = re.sub(pattern, lambda _, v=value: v, text, flags=re.IGNORECASE)
    return text


def mode_replacements(config, mode):
    for spec in config.get("modes", []):
        if spec["name"] == mode:
            return spec.get("replacements", {})
    return {}


def pane_title():
    result = subprocess.run(
        ["osascript", "-e", TITLE_SCRIPT], capture_output=True, text=True, timeout=10, check=True
    )
    return result.stdout.strip()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("-c", "--config", help="JSON config file")
    parser.add_argument("-m", "--mode", help="apply this mode's replacements")
    parser.add_argument("-t", "--title", help="use this pane title instead of asking iTerm2")
    args = parser.parse_args(argv)
    text = sys.stdin.read()
    try:
        config = config_module.load(args.config)
        text = expand(text, mode_replacements(config, args.mode))
        text = expand(text, config.get("snippets", {}))
        title = pane_title() if args.title is None else args.title
        text = rewrite(text, prefix_for(title, config), skill_names(config))
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        pass
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
