"""Typing dictation into Windows App without ever pressing Enter."""

import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "src" / "spokenly_kit" / "assets" / "vm_type.sh"
RDP = "com.microsoft.rdc.macos"
pytestmark = pytest.mark.skipif(os.name == "nt", reason="bash script for macOS")


def dictate(tmp_path, text, front, typing_exit=0):
    stub = tmp_path / "osascript"
    stub.write_text(
        "#!/bin/bash\n"
        f'if [ "$1" = -e ]; then echo "{front}"; exit 0; fi\n'
        f'cat >/dev/null; printf %s "$2" >"{tmp_path}/typed"; exit {typing_exit}\n'
    )
    stub.chmod(0o755)
    control = tmp_path / "control"
    control.touch()
    env = {"PATH": f"{tmp_path}:/usr/bin:/bin", "SPOKENLY_CONTROL_FILE": str(control)}
    result = subprocess.run(
        ["/bin/bash", str(SCRIPT)], input=text, capture_output=True, text=True, env=env
    )
    typed = tmp_path / "typed"
    return result, control.read_text(), typed.read_text() if typed.exists() else None


def test_given_windows_app_when_dictating_lines_then_types_one_line_and_skips_insert(tmp_path):
    result, control, typed = dictate(tmp_path, "it’s “one”\ntwo\r\n", RDP)
    assert typed == result.stdout
    assert typed.split() == ["it's", '"one"', "two"]
    assert "\n" not in typed and "\r" not in typed
    assert control == "output_mode=history_only\n"


def test_given_another_app_when_dictating_then_spokenly_inserts_as_usual(tmp_path):
    result, control, typed = dictate(tmp_path, "one\ntwo", "com.apple.Notes")
    assert (result.stdout, control, typed) == ("one two", "", None)


def test_given_typing_fails_when_dictating_then_reports_it(tmp_path):
    result, _, _ = dictate(tmp_path, "one", RDP, typing_exit=1)
    assert result.returncode == 1
    assert "history" in result.stderr
