#!/usr/bin/env python3
"""Run a Spokenly command sent by another host, without passing it through a shell."""

import argparse
import json
import os
import sys
from pathlib import Path

CONFIG = Path(__file__).resolve().with_name("remote_gate.json")


def refusal(argv, config):
    if not argv:
        return "no command given"
    if argv[0] not in config["allowed_commands"]:
        return f"'{argv[0]}' is not allowed from another host"
    if any(ord(char) < 32 for arg in argv[1:] for char in arg):
        return "arguments may not contain control characters"
    return None


def decode(payload):
    return [part.decode() for part in payload.split(b"\0")[:-1]]


def main(args=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-c", "--config", type=Path, default=CONFIG)
    options = parser.parse_args(args)
    config = json.loads(options.config.read_text())
    argv = decode(sys.stdin.buffer.read())
    reason = refusal(argv, config)
    if reason:
        print(f"spokenly remote: {reason}", file=sys.stderr)
        return 2
    cli = config["cli"]
    os.execv(cli, [cli, *argv])


if __name__ == "__main__":
    sys.exit(main())
