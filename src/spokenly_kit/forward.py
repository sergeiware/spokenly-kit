#!/usr/bin/env python3
"""spokenly on a host without the app: forward the command to the Mac that runs it."""

import json
import os
import subprocess
import sys
from pathlib import Path

CONFIG_PATHS = (
    Path.home() / ".config" / "spokenly-forward.json",
    Path("/etc/spokenly-forward.json"),
)


def load_config(paths=CONFIG_PATHS):
    override = os.environ.get("SPOKENLY_FORWARD_CONFIG")
    for path in [Path(override)] if override else paths:
        if path.is_file():
            return json.loads(path.read_text())
    return None


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    config = load_config()
    if config is None:
        print("spokenly: no forward config found", file=sys.stderr)
        return 2
    payload = b"".join(arg.encode() + b"\0" for arg in argv or ["--help"])
    command = [
        "ssh",
        "-T",
        "-o",
        "BatchMode=yes",
        "-o",
        "ConnectTimeout=10",
        *config.get("ssh_options", []),
        config["destination"],
        config["remote_command"],
    ]
    return subprocess.run(command, input=payload, check=False).returncode


if __name__ == "__main__":
    sys.exit(main())
