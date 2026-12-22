#!/usr/bin/env python3
"""Run on the Mac: give a Linux host a spokenly command that forwards to this Mac."""

import argparse
import json
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from . import config as config_module

HERE = Path(__file__).resolve().parent
INSTALL_DIR = Path.home() / ".local" / "share" / "spokenly-kit"
TITLES_LINE = 'source "$HOME/.local/share/spokenly-kit/titles.sh"'


def gate_command(install_dir=INSTALL_DIR):
    return f"/usr/bin/python3 {install_dir / 'remote_gate.py'}"


def authorized_line(public_key, command, allowed_from):
    kind, body, *comment = public_key.split()
    if not kind.startswith(("ssh-", "ecdsa-", "sk-")):
        raise ValueError("not a public key")
    return " ".join([f'restrict,from="{allowed_from}",command="{command}"', kind, body, *comment])


def with_key(existing, line):
    body = line.rpartition('" ')[2].split()[1]
    if body in existing:
        return existing
    separator = "" if not existing or existing.endswith("\n") else "\n"
    return f"{existing}{separator}{line}\n"


def remote(host, command, stdin=None):
    return subprocess.run(
        ["ssh", "-o", "BatchMode=yes", host, command],
        input=stdin,
        capture_output=True,
        check=True,
    ).stdout.decode()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-H", "--host", required=True, help="ssh name of the Linux host")
    parser.add_argument("-d", "--destination", required=True, help="user@address of this Mac")
    parser.add_argument(
        "-a",
        "--authorize",
        action="store_true",
        help="allow the host's public key to run the gate only",
    )
    parser.add_argument(
        "-k", "--key", default="~/.ssh/id_ed25519.pub", help="public key path on the Linux host"
    )
    parser.add_argument("-c", "--config", help="JSON config file")
    options = parser.parse_args(argv)
    config = config_module.load(options.config)

    INSTALL_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(HERE / "remote_gate.py", INSTALL_DIR / "remote_gate.py")
    (INSTALL_DIR / "remote_gate.json").write_text(json.dumps(config["remote_gate"], indent=2))

    if options.authorize:
        public_key = remote(options.host, f"cat {options.key}").strip()
        authorized = Path.home() / ".ssh" / "authorized_keys"
        existing = authorized.read_text() if authorized.exists() else ""
        updated = with_key(
            existing, authorized_line(public_key, gate_command(), config["ssh_allowed_from"])
        )
        if updated != existing:
            authorized.write_text(updated)
            authorized.chmod(0o600)

    forward = {"destination": options.destination, "remote_command": gate_command()}
    remote(
        options.host,
        "sudo -n tee /etc/spokenly-forward.json >/dev/null",
        json.dumps(forward, indent=2).encode(),
    )
    remote(
        options.host,
        "sudo -n tee /usr/local/bin/spokenly >/dev/null",
        (HERE / "forward.py").read_bytes(),
    )
    remote(
        options.host,
        "sudo -n chmod 755 /usr/local/bin/spokenly && sudo -n chmod 644 /etc/spokenly-forward.json",
    )
    remote(
        options.host,
        "mkdir -p ~/.local/share/spokenly-kit && cat > ~/.local/share/spokenly-kit/titles.sh",
        (HERE / "assets" / "titles.sh").read_bytes(),
    )
    line = shlex.quote(TITLES_LINE)
    remote(options.host, f"grep -qxF {line} ~/.bashrc || printf '%s\\n' {line} >> ~/.bashrc")
    print(f"installed spokenly on {options.host}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
