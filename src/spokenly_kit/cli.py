"""The spokenly-kit command."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import config as config_module
from . import dictionary, install_remote, migrate_superwhisper, sync
from .prescript import skill_names

PASS_THROUGH = {
    "migrate-superwhisper": migrate_superwhisper.main,
    "install-remote": install_remote.main,
}
TITLES = Path(__file__).with_name("assets") / "titles.sh"
DEFAULT_SOURCE = Path("~/.config/spokenly-kit/dictionary.json")


def with_line(text: str, line: str) -> str:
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


def verify_source_setup(source_path: Path, overlay_path: Path | None = None) -> int:
    source = dictionary.load_json(source_path)
    _, overlay = dictionary.resolve_overlay(source, overlay_path)
    compiled = dictionary.build_compiled(source, overlay=overlay)
    report = dictionary.sync_live(
        source_path,
        {"overlay_path": overlay_path, "apply": False, "update_modes": True},
    )
    problems: list[str] = []
    if report["replacements_to_add"]:
        problems.append(f"global replacements missing: {report['replacements_to_add']}")
    if report["replacements_to_remove"]:
        problems.append(f"global replacements extra/stale: {report['replacements_to_remove']}")
    if report["modes_changed"]:
        problems.append("modes out of sync with source dictionary")
    compiled_path = Path(compiled["install_dir"]).expanduser() / "compiled.json"
    if not compiled_path.is_file():
        problems.append(f"missing compiled artifact: {compiled_path}")
    mode_count = 1 + len([c for c in compiled["clients"].values() if c.get("mode_name")])
    print(
        "\n".join(problems)
        or (
            f"ok: {len(compiled['global_replacements'])} global replacements, "
            f"{len(compiled['skills'])} skills, {mode_count} modes"
        )
    )
    return 1 if problems else 0


def verify_setup(config):
    names = skill_names(config)
    problems = [f"no spoken trigger: {n}" for n in missing_triggers(names, sync.listed_rules())]
    problems += [f"no mode: {n}" for n in missing_modes(config, sync.read_mode_store())]
    print("\n".join(problems) or f"ok: {len(names)} skills, {len(config['modes'])} modes")
    return 1 if problems else 0


def source_titles(rc: Path) -> None:
    line = f'source "{TITLES}"'
    rc = rc.expanduser()
    text = rc.read_text() if rc.exists() else ""
    updated = with_line(text, line)
    if updated != text:
        rc.write_text(updated)


def _resolve_source_path(raw: Path | None) -> Path:
    if raw is not None:
        return raw.expanduser()
    env_src = Path(
        dictionary.os.environ.get("SPOKENLY_KIT_SOURCE", str(DEFAULT_SOURCE))
    ).expanduser()
    return env_src


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="spokenly-kit", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    p_build = commands.add_parser("build", help="compile source dictionary + overlay + skills")
    p_build.add_argument("--source", type=Path, default=None)
    p_build.add_argument("--overlay", type=Path, default=None)
    p_build.add_argument("--output", type=Path, default=None)

    p_add = commands.add_parser("add", help="add one replacement or skill alias to the source")
    p_add.add_argument("original", help="spoken phrase heard by dictation")
    p_add.add_argument("replacement", help="target text or skill name")
    p_add.add_argument("--source", type=Path, default=None)
    p_add.add_argument("--overlay", type=Path, default=None)
    p_add.add_argument("--skill", action="store_true", help="add as a prefix-free skill alias")
    p_add.add_argument("--suffix", default="", help="optional argument suffix for a skill alias")
    p_add.add_argument("--private", action="store_true", help="write to the private overlay file")
    p_add.add_argument("--no-sync", action="store_true", help="only edit the file; do not sync")

    p_audit = commands.add_parser("audit-live", help="classify all live Spokenly replacements")
    p_audit.add_argument("--source", type=Path, default=None)
    p_audit.add_argument("--overlay", type=Path, default=None)
    p_audit.add_argument("--replacements-file", type=Path, default=None)

    p_sync = commands.add_parser("sync", help="sync source dictionary and modes into Spokenly")
    p_sync.add_argument("--source", type=Path, default=None)
    p_sync.add_argument("--overlay", type=Path, default=None)
    p_sync.add_argument("--install-dir", type=Path, default=None)
    p_sync.add_argument("--apply", action="store_true")
    p_sync.add_argument("--modes", action="store_true")
    p_sync.add_argument("--import-app-entries", action="store_true")
    p_sync.add_argument("--import-to-private", action="store_true")
    p_sync.add_argument("--backup-dir", type=Path, default=None)
    p_sync.add_argument("--force-restart", action="store_true")

    p_restore = commands.add_parser("restore", help="restore Spokenly preferences from a backup")
    p_restore.add_argument("backup_dir", type=Path)
    p_restore.add_argument("--force-restart", action="store_true")

    p_watch = commands.add_parser("watch", help="install LaunchAgent watcher for source & skills")
    p_watch.add_argument("--source", type=Path, default=None)
    p_watch.add_argument("--overlay", type=Path, default=None)
    p_watch.add_argument("--install-dir", type=Path, default=None)

    for name, text in (
        ("add-skills", "add a spoken trigger for every installed skill"),
        ("write-modes", "add triggers and rewrite the modes (restarts Spokenly)"),
        ("watch-skills", "add triggers by itself whenever skills change (macOS)"),
        ("verify-setup", "report skills without a trigger and missing modes"),
        ("title-panes", "name terminal panes after the client, from your shell rc file"),
    ):
        command = commands.add_parser(name, help=text, description=text)
        command.add_argument("-c", "--config", help="JSON config file")
        if name == "verify-setup":
            command.add_argument("--source", type=Path, default=None)
            command.add_argument("--overlay", type=Path, default=None)
        if name == "title-panes":
            command.add_argument("-s", "--shell-rc", type=Path, required=True)
    for name in PASS_THROUGH:
        commands.add_parser(name, help=f"see {name} -h")
    return parser


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in PASS_THROUGH:
        return PASS_THROUGH[argv[0]](argv[1:])
    args = _build_parser().parse_args(argv)

    if args.command == "build":
        src_path = _resolve_source_path(args.source)
        source = dictionary.load_json(src_path)
        _, overlay = dictionary.resolve_overlay(source, args.overlay)
        compiled = dictionary.build_compiled(source, overlay=overlay)
        rendered = json.dumps(compiled, indent=2, sort_keys=True) + "\n"
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(rendered, encoding="utf-8")
        else:
            sys.stdout.write(rendered)
        return 0

    if args.command == "add":
        src_path = _resolve_source_path(args.source)
        added = dictionary.add_entry_to_source(
            src_path,
            args.original,
            args.replacement,
            is_skill=args.skill,
            suffix=args.suffix,
            to_private=args.private,
            overlay_path=args.overlay,
        )
        out = {"added": added}
        if not args.no_sync:
            out["sync"] = dictionary.sync_live(
                src_path,
                {"overlay_path": args.overlay, "apply": True, "update_modes": False},
            )
        sys.stdout.write(json.dumps(out, indent=2) + "\n")
        return 0

    if args.command == "audit-live":
        src_path = _resolve_source_path(args.source)
        source = dictionary.load_json(src_path)
        _, overlay = dictionary.resolve_overlay(source, args.overlay)
        live = (
            json.loads(args.replacements_file.read_text(encoding="utf-8"))
            if args.replacements_file
            else json.loads(dictionary._run_cmd(dictionary._spokenly_bin(), "replacements", "list"))
        )
        report = dictionary.classify_live_replacements(live, source, overlay)
        sys.stdout.write(json.dumps(report, indent=2) + "\n")
        return 0

    if args.command == "sync":
        src_path = _resolve_source_path(args.source)
        report = dictionary.sync_live(
            src_path,
            {
                "overlay_path": args.overlay,
                "install_dir": args.install_dir,
                "apply": args.apply,
                "update_modes": args.modes,
                "import_app_entries": args.import_app_entries,
                "import_to_private": args.import_to_private,
                "backup_dir": args.backup_dir,
                "force_restart": args.force_restart,
            },
        )
        sys.stdout.write(json.dumps(report, indent=2) + "\n")
        return 0

    if args.command == "restore":
        report = dictionary.restore_backup(args.backup_dir, force_restart=args.force_restart)
        sys.stdout.write(json.dumps(report, indent=2) + "\n")
        return 0

    if args.command == "watch":
        src_path = _resolve_source_path(args.source)
        report = dictionary.install_watcher(
            src_path, overlay_path=args.overlay, install_dir=args.install_dir
        )
        sys.stdout.write(json.dumps(report, indent=2) + "\n")
        return 0

    if args.command == "title-panes":
        source_titles(args.shell_rc)
        return 0
    config = config_module.load(args.config)
    if args.command == "verify-setup":
        if args.source is not None or dictionary.os.environ.get("SPOKENLY_KIT_SOURCE"):
            return verify_source_setup(_resolve_source_path(args.source), args.overlay)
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
