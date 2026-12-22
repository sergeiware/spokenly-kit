"""The spokenly-kit command."""

import argparse
import sys
from pathlib import Path

from . import config as config_module
from . import install_remote, migrate_superwhisper, sync
from .prescript import skill_names

PASS_THROUGH = {
    "migrate-superwhisper": migrate_superwhisper.main,
    "install-remote": install_remote.main,
}
TITLES = Path(__file__).with_name("assets") / "titles.sh"


def with_line(text, line):
    if line in text.splitlines():
        return text
    separator = "" if not text or text.endswith("\n") else "\n"
    return f"{text}{separator}{line}\n"


def missing_triggers(names, rules):
    spoken = {rule["original"].casefold() for rule in rules}
    return sorted(n for n in names if f"slash {n.replace('-', ' ')}".casefold() not in spoken)


def missing_modes(config, store):
    present = {item["value"]["name"] for item in store["envelope"]["items"]}
    return [mode["name"] for mode in config["modes"] if mode["name"] not in present]


def verify_setup(config):
    names = skill_names(config)
    problems = [f"no spoken trigger: {n}" for n in missing_triggers(names, sync.listed_rules())]
    problems += [f"no mode: {n}" for n in missing_modes(config, sync.read_mode_store())]
    print("\n".join(problems) or f"ok: {len(names)} skills, {len(config['modes'])} modes")
    return 1 if problems else 0


def source_titles(rc):
    line = f'source "{TITLES}"'
    rc = rc.expanduser()
    text = rc.read_text() if rc.exists() else ""
    updated = with_line(text, line)
    if updated != text:
        rc.write_text(updated)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in PASS_THROUGH:
        return PASS_THROUGH[argv[0]](argv[1:])
    parser = argparse.ArgumentParser(prog="spokenly-kit", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, text in (
        ("add-skills", "add a spoken trigger for every installed skill"),
        ("write-modes", "add triggers and rewrite the modes (restarts Spokenly)"),
        ("watch-skills", "add triggers by itself whenever skills change (macOS)"),
        ("verify-setup", "report skills without a trigger and missing modes"),
        ("title-panes", "name terminal panes after the client, from your shell rc file"),
    ):
        command = commands.add_parser(name, help=text, description=text)
        command.add_argument("-c", "--config", help="JSON config file")
        if name == "title-panes":
            command.add_argument("-s", "--shell-rc", type=Path, required=True)
    for name in PASS_THROUGH:
        commands.add_parser(name, help=f"see {name} -h")
    args = parser.parse_args(argv)
    if args.command == "title-panes":
        source_titles(args.shell_rc)
        return 0
    config = config_module.load(args.config)
    if args.command == "verify-setup":
        return verify_setup(config)
    if args.command == "watch-skills":
        sync.watch_skills(config, args.config)
        print(f"watching skills as {sync.AGENT}")
        return 0
    added, total = sync.add_rules(config)
    print(f"added {added} rules, {total} total")
    if args.command == "write-modes":
        sync.write_modes(config, args.config and Path(args.config).expanduser().resolve())
        print(f"wrote {len(config['modes'])} modes")
    return 0
