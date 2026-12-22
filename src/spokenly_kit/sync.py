"""Spoken skill triggers, modes and the skill watcher."""

import copy
import json
import os
import plistlib
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

from .prescript import skill_names

DOMAIN = "app.spokenly"
APPLE_EPOCH = 978307200
AGENT = "com.spokenly-kit.add-skills"


def spoken_rules(names, existing, bare_phrases=False, bare_excludes=()):
    taken = {original.casefold() for original in existing}
    rules = []
    for name in sorted(names):
        words = name.replace("-", " ")
        phrases = [f"{words} skill", f"slash {words}"]
        if bare_phrases and "-" in name and name not in bare_excludes:
            phrases.append(words)
        rules.extend((p, f"/{name}") for p in phrases if p.casefold() not in taken)
    return rules


def run(*args):
    return subprocess.run(args, capture_output=True, text=True, check=True).stdout


def listed_rules():
    return json.loads(run("spokenly", "replacements", "list"))


def add_rules(config):
    current = {r["original"].casefold(): r["replacement"] for r in listed_rules()}
    renamed = config["renamed"]
    for original, target in renamed.items():
        if current.get(original.casefold()) not in (None, target):
            run("spokenly", "replacements", "remove", original)
            del current[original.casefold()]
    wanted = [(o, t) for o, t in renamed.items() if o.casefold() not in current]
    taken = list(current) + [o for o, _ in wanted]
    wanted += spoken_rules(
        skill_names(config), taken, config["bare_phrases"], config["bare_phrase_excludes"]
    )
    for original, target in wanted:
        run("spokenly", "replacements", "add", original, target, "--timing", "before-ai")
    return len(wanted), len(current) + len(wanted)


def script_command(title, mode=None, config_path=None):
    parts = [sys.executable, "-m", "spokenly_kit.prescript"]
    for flag, value in (("-c", config_path), ("-m", mode), ("-t", title)):
        if value is not None:
            parts += [flag, str(value)]
    return shlex.join(parts)


def build_modes(store, config, now, config_path=None):
    store = copy.deepcopy(store)
    items = store["envelope"]["items"]
    base = items[0]["value"]
    by_name = {item["value"]["name"]: item for item in items}
    items[0]["value"]["preScript"] = script_command(
        config["default_mode_title"], config_path=config_path
    )
    items[0]["updatedAt"] = now
    for spec in config["modes"]:
        item = by_name.get(spec["name"])
        if item is None:
            value = copy.deepcopy(base)
            value.pop("shortcut", None)
            value.update(id=str(uuid.uuid4()).upper(), name=spec["name"], shortcutsMac=[])
            item = {"value": value}
            items.append(item)
        item["updatedAt"] = now
        mode = spec["name"] if spec.get("replacements") else None
        item["value"].update(
            preScript=script_command(spec["title"], mode, config_path),
            websites=spec.get("websites", []),
            appBundleIdentifiers=spec.get("apps", []),
        )
    store["envelope"]["orderUpdatedAt"] = now
    store["dirty"] = True
    return store


def read_mode_store():
    exported = run("defaults", "export", DOMAIN, "-")
    return json.loads(plistlib.loads(exported.encode())["modes.v2"])


def running():
    return subprocess.run(["pgrep", "-x", "Spokenly"], capture_output=True).returncode == 0


def write_modes(config, config_path=None):
    run("osascript", "-e", 'tell application "Spokenly" to quit')
    for _ in range(50):
        if not running():
            break
        time.sleep(0.2)
    else:
        raise SystemExit("Spokenly did not quit; modes unchanged")
    try:
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "spokenly.plist"
            run("defaults", "export", DOMAIN, str(path))
            prefs = plistlib.loads(path.read_bytes())
            shutil.copy2(path, Path.home() / f"spokenly-defaults-{int(time.time())}.plist")
            store = build_modes(
                json.loads(prefs["modes.v2"]), config, time.time() - APPLE_EPOCH, config_path
            )
            prefs["modes.v2"] = json.dumps(store).encode()
            path.write_bytes(plistlib.dumps(prefs))
            run("defaults", "import", DOMAIN, str(path))
    finally:
        run("open", "-a", "Spokenly")


def watch_plist(config, log, config_path=None):
    arguments = [sys.executable, "-m", "spokenly_kit", "add-skills"]
    if config_path is not None:
        arguments += ["-c", str(Path(config_path).expanduser().resolve())]
    return {
        "Label": AGENT,
        "ProgramArguments": arguments,
        "EnvironmentVariables": {"PATH": "/usr/local/bin:/usr/bin:/bin"},
        "WatchPaths": [str(Path(d).expanduser()) for d in config["skill_dirs"]],
        "RunAtLoad": True,
        "StandardOutPath": str(log),
        "StandardErrorPath": str(log),
    }


def watch_skills(config, config_path=None):
    agents = Path.home() / "Library" / "LaunchAgents"
    agents.mkdir(parents=True, exist_ok=True)
    log = Path.home() / "Library" / "Logs" / "spokenly-kit.log"
    path = agents / f"{AGENT}.plist"
    path.write_bytes(plistlib.dumps(watch_plist(config, log, config_path)))
    domain = f"gui/{os.getuid()}"
    subprocess.run(["launchctl", "bootout", f"{domain}/{AGENT}"], capture_output=True)
    run("launchctl", "bootstrap", domain, str(path))
