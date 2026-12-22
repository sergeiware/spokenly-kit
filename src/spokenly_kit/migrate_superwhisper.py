#!/usr/bin/env python3
"""Copy Superwhisper replacements and vocabulary into Spokenly.

Without --apply nothing is written: the script prints what it would add.
"""

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

SETTINGS = Path.home() / "superwhisper" / "settings" / "settings.json"
BACKUP = Path.home() / "spokenly-replacements-backup.json"


def load_replacements(data):
    """Return (pairs, dropped): one (original, with) per original, the last entry winning."""
    seen = {}
    dropped = []
    for item in data["replacements"]:
        key = item["original"].casefold()
        if key in seen:
            dropped.append(seen[key])
        seen[key] = (item["original"], item["with"])
    return list(seen.values()), dropped


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("-s", "--settings", type=Path, default=SETTINGS)
    parser.add_argument("-b", "--backup", type=Path, default=BACKUP)
    parser.add_argument("-a", "--apply", action="store_true", help="write to Spokenly")
    parser.add_argument("-v", "--vocabulary", action="store_true", help="print the vocabulary only")
    args = parser.parse_args(argv)

    data = json.loads(args.settings.read_text(encoding="utf-8"))
    if args.vocabulary:
        print(", ".join(data["vocabulary"]))
        return 0

    pairs, dropped = load_replacements(data)
    print(
        f"{len(data['replacements'])} replacements, {len(pairs)} to add, "
        f"{len(dropped)} duplicate originals"
    )
    for original, replacement in dropped:
        print(f"  dropped (a later entry wins): {original!r} -> {replacement!r}")

    if not args.apply:
        for original, replacement in pairs:
            print(f"  would add: {original!r} -> {replacement!r}")
        return 0

    cli = shutil.which("spokenly")
    if not cli:
        print(
            "spokenly CLI not found: Spokenly Settings > Privacy & Updates > Install CLI",
            file=sys.stderr,
        )
        return 2
    if args.backup.exists():
        print(f"keeping the existing backup {args.backup}")
    else:
        current = subprocess.run(
            [cli, "replacements", "list"], capture_output=True, text=True, check=True
        )
        args.backup.write_text(current.stdout, encoding="utf-8")
        print(f"backed up current rules to {args.backup}")

    failed = []
    for original, replacement in pairs:
        command = [cli, "replacements", "add", original, replacement, "--timing", "before-ai"]
        if subprocess.run(command, capture_output=True, text=True).returncode:
            failed.append(original)
    print(f"added {len(pairs) - len(failed)} of {len(pairs)}")
    for original in failed:
        print(f"  failed: {original!r}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
