"""Spokenly commands forwarded from another host."""

import json
import os
import subprocess
import sys
from pathlib import Path

from spokenly_kit import install_remote

TOOLS = Path(install_remote.__file__).parent


def run_forwarded(tmp_path, args):
    cli = tmp_path / "cli"
    cli.write_text(f"#!{sys.executable}\nimport json, sys\nprint(json.dumps(sys.argv[1:]))\n")
    gate_config = tmp_path / "gate.json"
    gate_config.write_text(json.dumps({"cli": str(cli), "allowed_commands": ["replacements"]}))
    ssh = tmp_path / "ssh"
    ssh.write_text(
        f'#!/bin/sh\nexec {sys.executable} "{TOOLS / "remote_gate.py"}" -c "{gate_config}"\n'
    )
    for script in (cli, ssh):
        script.chmod(0o755)
    config = tmp_path / "forward.json"
    config.write_text(json.dumps({"destination": "user@example.com", "remote_command": "gate"}))
    env = {
        **os.environ,
        "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}",
        "SPOKENLY_FORWARD_CONFIG": str(config),
    }
    return subprocess.run(
        [sys.executable, str(TOOLS / "forward.py"), *args],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_given_spaces_and_quotes_when_forwarded_then_arguments_arrive_unchanged(tmp_path):
    args = ["replacements", "add", 'cloud code, clod\'s "code"', "$(echo x); `id`"]
    result = run_forwarded(tmp_path, args)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == args


def test_given_blocked_command_when_forwarded_then_cli_does_not_run(tmp_path):
    result = run_forwarded(tmp_path, ["history", "last"])
    assert result.returncode == 2
    assert result.stdout == ""
    assert "not allowed" in result.stderr


def test_given_newline_in_replacement_when_forwarded_then_it_is_refused(tmp_path):
    result = run_forwarded(tmp_path, ["replacements", "add", "go", "run this\n"])
    assert result.returncode == 2
    assert result.stdout == ""


def test_given_key_already_authorized_when_adding_then_file_is_unchanged():
    line = install_remote.authorized_line("ssh-ed25519 AAAAC3Nz host", "gate", "192.0.2.0/24")
    once = install_remote.with_key("ssh-rsa AAAAB3 other", line)
    assert once == f"ssh-rsa AAAAB3 other\n{line}\n"
    assert install_remote.with_key(once, line) == once
    assert line.startswith('restrict,from="192.0.2.0/24",command="gate" ssh-ed25519 ')
