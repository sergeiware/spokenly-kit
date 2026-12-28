"""Single-source Spokenly dictionary builder, per-client prescript, and sync."""

from __future__ import annotations

import argparse
import copy
import json
import os
import plistlib
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

DOMAIN = "app.spokenly"
APPLE_EPOCH = 978307200
LAUNCHD_AGENT = "com.spokenly-kit.sync"
LEGACY_AGENTS = ("com.spokenly-tools.add-skills", "com.spokenly-kit.add-skills")
DEFAULT_INSTALL_DIR = Path("~/.local/share/spokenly-kit").expanduser()

ITERM_TITLE_SCRIPT = (
    'tell application id "com.googlecode.iterm2" '
    "to get name of current session of current tab of current window"
)


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(Path(path).expanduser().read_text(encoding="utf-8"))


def save_json(path: Path, data: dict[str, Any]) -> None:
    target = Path(path).expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def resolve_overlay(
    source: dict[str, Any], overlay_path: Path | None
) -> tuple[Path | None, dict[str, Any] | None]:
    raw = overlay_path or source.get("private_overlay_path")
    if not raw:
        return None, None
    resolved = Path(raw).expanduser()
    if resolved.is_file():
        return resolved, load_json(resolved)
    return resolved, None


def discover_skill_names(source: dict[str, Any]) -> list[str]:
    names: set[str] = set(source.get("extra_skills") or [])
    for directory in source.get("skill_dirs") or []:
        root = Path(directory).expanduser()
        if root.is_dir():
            for child in root.iterdir():
                if child.is_dir() and (child / "SKILL.md").is_file():
                    names.add(child.name)
    for spec in (source.get("skill_aliases") or {}).values():
        if isinstance(spec, dict) and spec.get("skill"):
            names.add(str(spec["skill"]))
    return sorted(names)


def _spoken_phrases_for_skill(
    skill: str,
    *,
    bare_phrases: bool,
    bare_excludes: set[str],
) -> list[str]:
    words = skill.replace("-", " ")
    phrases = [f"{words} skill", f"slash {words}"]
    if bare_phrases and "-" in skill and skill not in bare_excludes:
        phrases.append(words)
    return phrases


def build_compiled(
    source: dict[str, Any],
    *,
    overlay: dict[str, Any] | None = None,
    skill_names_override: list[str] | None = None,
) -> dict[str, Any]:
    """Compile source dictionary + optional private overlay + skills into deterministic output."""
    skills = (
        sorted(set(skill_names_override))
        if skill_names_override is not None
        else discover_skill_names(source)
    )
    bare_phrases = bool(source.get("bare_phrases", True))
    bare_excludes = set(source.get("bare_phrase_excludes") or [])

    core_map = {str(k): str(v) for k, v in (source.get("core_replacements") or {}).items()}
    overlay_map = {
        str(k): str(v)
        for k, v in ((overlay or {}).get("replacements") or {}).items()
    }
    global_replacements: dict[str, str] = {}
    for k in sorted(core_map, key=str.casefold):
        global_replacements[k] = core_map[k]
    for k in sorted(overlay_map, key=str.casefold):
        global_replacements[k] = overlay_map[k]

    aliases = source.get("skill_aliases") or {}
    clients_out: dict[str, dict[str, Any]] = {}

    for client in source.get("clients") or []:
        cid = str(client["id"])
        prefix = client.get("prefix")
        skill_map: dict[str, str] = {}
        if prefix is not None:
            for phrase, spec in sorted(
                aliases.items(), key=lambda kv: (-len(kv[0]), kv[0].lower())
            ):
                if isinstance(spec, dict) and spec.get("skill"):
                    target = f"{prefix}{spec['skill']}{spec.get('suffix', '')}"
                    skill_map[str(phrase)] = target
            taken_lower = {k.casefold() for k in skill_map}
            for skill in skills:
                for phrase in _spoken_phrases_for_skill(
                    skill, bare_phrases=bare_phrases, bare_excludes=bare_excludes
                ):
                    if phrase.casefold() not in taken_lower:
                        skill_map[phrase] = f"{prefix}{skill}"
                        taken_lower.add(phrase.casefold())

        ordered_map = dict(sorted(skill_map.items(), key=lambda kv: (-len(kv[0]), kv[0].lower())))
        clients_out[cid] = {
            "id": cid,
            "mode_name": client.get("mode_name"),
            "prefix": prefix,
            "is_default": bool(client.get("is_default", False)),
            "apps": list(client.get("apps") or []),
            "websites": list(client.get("websites") or []),
            "title_words": list(client.get("title_words") or []),
            "title_prefixes": list(client.get("title_prefixes") or []),
            "skill_replacements": ordered_map,
        }

    return {
        "schema_version": int(source.get("schema_version", 1)),
        "install_dir": str(source.get("install_dir") or DEFAULT_INSTALL_DIR),
        "skills": skills,
        "snippets": dict(sorted((source.get("snippets") or {}).items())),
        "global_replacements": global_replacements,
        "core_keys": sorted(core_map.keys(), key=str.casefold),
        "private_overlay_keys": sorted(overlay_map.keys(), key=str.casefold),
        "clients": clients_out,
        "terminal_mode": dict(source.get("terminal_mode") or {}),
    }


def add_entry_to_source(
    source_path: Path,
    original: str,
    replacement: str,
    *,
    is_skill: bool = False,
    suffix: str = "",
    to_private: bool = False,
    overlay_path: Path | None = None,
) -> dict[str, Any]:
    """Add or update one replacement or skill alias in the git-tracked source file."""
    orig = original.strip()
    repl = replacement.strip()
    if not orig or not repl:
        raise ValueError("Both original and replacement must be non-empty.")

    if to_private:
        source = load_json(source_path)
        resolved_ov, ov_data = resolve_overlay(source, overlay_path)
        if resolved_ov is None:
            raise ValueError("No private_overlay_path configured and no --overlay supplied.")
        data = ov_data or {"schema_version": 1, "replacements": {}}
        repls = dict(data.get("replacements") or {})
        repls[orig] = repl
        data["replacements"] = dict(sorted(repls.items(), key=lambda kv: kv[0].casefold()))
        save_json(resolved_ov, data)
        return {
            "file": str(resolved_ov),
            "kind": "private_overlay",
            "original": orig,
            "value": repl,
        }

    source = load_json(source_path)
    if is_skill:
        skill_name = repl.lstrip("/@$")
        aliases = dict(source.get("skill_aliases") or {})
        spec: dict[str, str] = {"skill": skill_name}
        if suffix:
            spec["suffix"] = suffix
        aliases[orig] = spec
        source["skill_aliases"] = dict(sorted(aliases.items(), key=lambda kv: kv[0].casefold()))
        save_json(source_path, source)
        return {"file": str(source_path), "kind": "skill_alias", "original": orig, "value": spec}

    core = dict(source.get("core_replacements") or {})
    core[orig] = repl
    source["core_replacements"] = dict(sorted(core.items(), key=lambda kv: kv[0].casefold()))
    save_json(source_path, source)
    return {"file": str(source_path), "kind": "core", "original": orig, "value": repl}


def classify_live_replacements(
    live_rules: list[dict[str, Any]],
    source: dict[str, Any],
    overlay: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Classify every live Spokenly replacement: core, private_overlay, skill, or app_added."""
    core_lower = {k.casefold() for k in (source.get("core_replacements") or {})}
    priv_lower = {k.casefold() for k in ((overlay or {}).get("replacements") or {})}
    alias_lower = {k.casefold() for k in (source.get("skill_aliases") or {})}

    buckets: dict[str, list[dict[str, str]]] = {
        "core": [],
        "private_overlay": [],
        "skill_alias": [],
        "skill_auto": [],
        "app_added_untracked": [],
    }
    for rule in live_rules:
        orig = str(rule.get("original") or "")
        repl = str(rule.get("replacement") or "")
        low = orig.casefold()
        entry = {"original": orig, "replacement": repl}
        if low in core_lower:
            buckets["core"].append(entry)
        elif low in priv_lower:
            buckets["private_overlay"].append(entry)
        elif low in alias_lower:
            buckets["skill_alias"].append(entry)
        elif repl.startswith("/") and len(repl) > 1 and " " not in repl:
            buckets["skill_auto"].append(entry)
        else:
            buckets["app_added_untracked"].append(entry)

    return {
        "total": len(live_rules),
        "counts": {k: len(v) for k, v in buckets.items()},
        "buckets": buckets,
    }


def resolve_client_for_title(title: str, compiled: dict[str, Any]) -> str:
    """Resolve a terminal pane title (including tmux prefixes c-/cx-/g-/p-) to a client id."""
    fallback = str((compiled.get("terminal_mode") or {}).get("fallback_client") or "normal")
    if not title or not title.strip():
        return fallback
    clients = compiled.get("clients") or {}
    prefix_pairs: list[tuple[str, str]] = []
    for cid, spec in clients.items():
        for pref in spec.get("title_prefixes") or []:
            prefix_pairs.append((str(pref), cid))
    for pref, cid in sorted(prefix_pairs, key=lambda kv: -len(kv[0])):
        if re.search(rf"(?:^|[\s:(\[])({re.escape(pref)})[\w-]", title, re.IGNORECASE):
            return cid
    for cid, spec in clients.items():
        for word in spec.get("title_words") or []:
            if re.search(rf"(?<![\w-]){re.escape(word)}(?![\w-])", title, re.IGNORECASE):
                return cid
    return fallback


def _expand_phrases(text: str, mapping: dict[str, str]) -> str:
    if not mapping or not text:
        return text
    ordered = sorted(mapping.keys(), key=lambda s: (-len(s), s.lower()))
    lookup = {k.casefold(): mapping[k] for k in ordered}
    parts = []
    for phrase in ordered:
        esc = re.escape(phrase)
        lead = r"(?<!\w)" if phrase[0].isalnum() else r"(?<!\S)"
        trail = r"(?!\w)" if phrase[-1].isalnum() else r"(?!\S)"
        parts.append(f"{lead}{esc}{trail}")
    pattern = re.compile("|".join(parts), re.IGNORECASE)
    return pattern.sub(lambda m: lookup[m.group(0).casefold()], text)


def _rewrite_slash_skills(text: str, prefix: str, skills: set[str]) -> str:
    if not skills or prefix == "/":
        return text

    def swap(match: re.Match[str]) -> str:
        name = match.group(1)
        return f"{prefix}{name}" if name in skills else match.group(0)

    return re.sub(r"(?<!\S)/([A-Za-z0-9][\w:-]*)(?![\w:/-])", swap, text)


def prescript_transform(
    text: str,
    compiled: dict[str, Any],
    *,
    client_id: str | None = None,
    title: str | None = None,
) -> str:
    """Deterministic Before-AI text transform for a Spokenly mode or focused terminal pane."""
    resolved_id = client_id or resolve_client_for_title(title or "", compiled)
    out = _expand_phrases(text, compiled.get("snippets") or {})
    client = (compiled.get("clients") or {}).get(resolved_id)
    if not client or client.get("prefix") is None:
        return out
    skill_map = client.get("skill_replacements") or {}
    if skill_map:
        out = _expand_phrases(out, skill_map)
    return _rewrite_slash_skills(out, str(client["prefix"]), set(compiled.get("skills") or []))


def query_iterm_pane_title() -> str:
    res = subprocess.run(
        ["osascript", "-e", ITERM_TITLE_SCRIPT],
        capture_output=True,
        text=True,
        timeout=5,
        check=True,
    )
    return res.stdout.strip()


def _prescript_command(compiled_path: Path, *, client_id: str | None) -> str:
    parts = [
        sys.executable,
        "-m",
        "spokenly_kit.dictionary",
        "prescript",
        "--compiled",
        str(compiled_path),
    ]
    if client_id is not None:
        parts += ["--client", client_id]
    return shlex.join(parts)


def build_spokenly_modes_store(
    store: dict[str, Any],
    compiled: dict[str, Any],
    *,
    compiled_path: Path,
    now: float,
) -> tuple[dict[str, Any], bool]:
    """Build updated Spokenly `modes.v2` store; returns `(new_store, changed)`."""
    updated = copy.deepcopy(store)
    items = updated["envelope"]["items"]
    base = copy.deepcopy(items[0]["value"])

    desired: list[dict[str, Any]] = []
    for cid, spec in (compiled.get("clients") or {}).items():
        mname = spec.get("mode_name")
        if not mname:
            continue
        desired.append(
            {
                "name": mname,
                "is_default": bool(spec.get("is_default", False)),
                "apps": list(spec.get("apps") or []),
                "websites": list(spec.get("websites") or []),
                "preScript": _prescript_command(compiled_path, client_id=cid),
            }
        )

    term = compiled.get("terminal_mode") or {}
    if term.get("mode_name"):
        desired.append(
            {
                "name": str(term["mode_name"]),
                "is_default": False,
                "apps": list(term.get("apps") or []),
                "websites": [],
                "preScript": _prescript_command(compiled_path, client_id=None),
            }
        )

    legacy_mode_names = {
        "Gemini Web",
        "Claude and ChatGPT Web",
        "Antigravity and IDEs",
        "ChatGPT and Codex",
    }
    changed = False

    before_len = len(items)
    items[:] = [it for it in items if it["value"]["name"] not in legacy_mode_names]
    if len(items) != before_len:
        changed = True
    by_name = {item["value"]["name"]: item for item in items}

    for spec in desired:
        if spec["is_default"]:
            item = items[0]
        else:
            item = by_name.get(spec["name"])
            if item is None:
                value = copy.deepcopy(base)
                value.pop("shortcut", None)
                value.update(id=str(uuid.uuid4()).upper(), name=spec["name"], shortcutsMac=[])
                item = {"value": value, "updatedAt": now}
                items.append(item)
                by_name[spec["name"]] = item
                changed = True

        val = item["value"]
        target_fields = {
            "preScript": spec["preScript"],
            "websites": spec["websites"],
            "appBundleIdentifiers": spec["apps"],
            "prompt": "",
        }
        if any(val.get(k) != v for k, v in target_fields.items()):
            val.update(target_fields)
            item["updatedAt"] = now
            changed = True

    if changed:
        updated["envelope"]["orderUpdatedAt"] = now
        updated["dirty"] = True
    return updated, changed


def _run_cmd(*args: str) -> str:
    return subprocess.run(args, capture_output=True, text=True, check=True).stdout


def _spokenly_bin() -> str:
    for candidate in ("/usr/local/bin/spokenly", "/opt/homebrew/bin/spokenly"):
        if Path(candidate).is_file():
            return candidate
    found = shutil.which("spokenly")
    if not found:
        raise FileNotFoundError("spokenly CLI not found in PATH or /usr/local/bin/spokenly")
    return found


def _spokenly_running() -> bool:
    return subprocess.run(["pgrep", "-x", "Spokenly"], capture_output=True).returncode == 0


def _spokenly_dictating() -> bool:
    try:
        out = subprocess.run(
            ["pmset", "-g", "assertions"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        ).stdout
    except OSError:
        return False
    low = out.lower()
    busy = "audio" in low or "record" in low or "preventuseridlesleep" in low
    return "spokenly" in low and busy


def backup_live_spokenly(backup_dir: Path) -> dict[str, str]:
    backup_dir.mkdir(parents=True, exist_ok=True)
    plist_path = backup_dir / "app.spokenly.plist"
    repl_path = backup_dir / "replacements.json"
    _run_cmd("defaults", "export", DOMAIN, str(plist_path))
    repl_path.write_text(_run_cmd(_spokenly_bin(), "replacements", "list"), encoding="utf-8")
    return {"backup_dir": str(backup_dir), "plist": str(plist_path), "replacements": str(repl_path)}


def restore_backup(backup_dir: Path, *, force_restart: bool = False) -> dict[str, Any]:
    plist_path = backup_dir / "app.spokenly.plist"
    if not plist_path.is_file():
        raise FileNotFoundError(f"Backup plist not found: {plist_path}")
    if _spokenly_running():
        if _spokenly_dictating() and not force_restart:
            raise RuntimeError("Spokenly appears to be actively dictating; refusing restart.")
        _run_cmd("osascript", "-e", 'tell application "Spokenly" to quit')
        for _ in range(50):
            if not _spokenly_running():
                break
            time.sleep(0.2)
    try:
        _run_cmd("defaults", "import", DOMAIN, str(plist_path))
    finally:
        _run_cmd("open", "-gj", "-a", "Spokenly")
        cli = _spokenly_bin()
        for _ in range(30):
            res = subprocess.run([cli, "replacements", "list"], capture_output=True, text=True)
            if res.returncode == 0:
                break
            time.sleep(0.3)
    return {"restored_from": str(plist_path), "status": "ok"}


def plan_replacement_sync(
    live_rules: list[dict[str, Any]],
    compiled: dict[str, Any],
    source: dict[str, Any],
    overlay: dict[str, Any] | None,
    *,
    previously_managed: set[str] | None = None,
) -> dict[str, Any]:
    """Compute idempotent add/remove plan for global replacements, preserving user app entries."""
    desired = compiled["global_replacements"]
    desired_by_low = {k.casefold(): (k, v) for k, v in desired.items()}
    classification = classify_live_replacements(live_rules, source, overlay)
    legacy_skill_lows = {
        e["original"].casefold()
        for e in (
            classification["buckets"]["skill_alias"] + classification["buckets"]["skill_auto"]
        )
    }
    prev_managed_lows = {k.casefold() for k in (previously_managed or set())}

    live_by_low: dict[str, list[dict[str, Any]]] = {}
    for r in live_rules:
        live_by_low.setdefault(str(r["original"]).casefold(), []).append(r)

    to_add: list[tuple[str, str]] = []
    to_remove: list[str] = []
    preserved_user: list[dict[str, str]] = []

    for low, entries in sorted(live_by_low.items()):
        orig = str(entries[0]["original"])
        repl = str(entries[0]["replacement"])
        if low in desired_by_low:
            want_orig, want_repl = desired_by_low[low]
            if len(entries) > 1 or repl != want_repl:
                to_remove.append(orig)
                to_add.append((want_orig, want_repl))
        elif low in legacy_skill_lows or low in prev_managed_lows:
            to_remove.append(orig)
        else:
            preserved_user.append({"original": orig, "replacement": repl})

    for low, (want_orig, want_repl) in sorted(desired_by_low.items()):
        if low not in live_by_low:
            to_add.append((want_orig, want_repl))

    return {
        "to_add": to_add,
        "to_remove": to_remove,
        "preserved_user_entries": preserved_user,
        "changed": bool(to_add or to_remove),
    }


def _load_managed_keys(state_path: Path) -> set[str]:
    if not state_path.is_file():
        return set()
    try:
        return set(json.loads(state_path.read_text(encoding="utf-8")).get("keys") or [])
    except ValueError:
        return set()


def _apply_modes_restart(
    compiled: dict[str, Any],
    *,
    compiled_path: Path,
    force_restart: bool,
) -> None:
    if _spokenly_running():
        if _spokenly_dictating() and not force_restart:
            raise RuntimeError("Spokenly appears to be actively dictating; refusing restart.")
        _run_cmd("osascript", "-e", 'tell application "Spokenly" to quit')
        for _ in range(50):
            if not _spokenly_running():
                break
            time.sleep(0.2)
        else:
            raise RuntimeError("Spokenly did not quit cleanly; modes unchanged.")
    try:
        with tempfile.TemporaryDirectory() as work:
            plist_tmp = Path(work) / "spokenly.plist"
            _run_cmd("defaults", "export", DOMAIN, str(plist_tmp))
            fresh_prefs = plistlib.loads(plist_tmp.read_bytes())
            fresh_store, _ = build_spokenly_modes_store(
                json.loads(fresh_prefs["modes.v2"]),
                compiled,
                compiled_path=compiled_path,
                now=time.time() - APPLE_EPOCH,
            )
            fresh_prefs["modes.v2"] = json.dumps(fresh_store).encode()
            plist_tmp.write_bytes(plistlib.dumps(fresh_prefs))
            _run_cmd("defaults", "import", DOMAIN, str(plist_tmp))
    finally:
        _run_cmd("open", "-gj", "-a", "Spokenly")
        cli = _spokenly_bin()
        for _ in range(30):
            res = subprocess.run([cli, "replacements", "list"], capture_output=True, text=True)
            if res.returncode == 0:
                break
            time.sleep(0.3)


def sync_live(source_path: Path, options: dict[str, Any]) -> dict[str, Any]:
    """Sync compiled dictionary and modes into Spokenly (dry-run unless options['apply'])."""
    apply = bool(options.get("apply", False))
    update_modes = bool(options.get("update_modes", False))
    import_app = bool(options.get("import_app_entries", False))
    force_restart = bool(options.get("force_restart", False))
    source = load_json(source_path)
    resolved_ov, overlay = resolve_overlay(source, options.get("overlay_path"))
    compiled = build_compiled(source, overlay=overlay)
    target_dir = options.get("install_dir") or Path(compiled["install_dir"]).expanduser()
    state_path = target_dir / "managed_state.json"

    cli = _spokenly_bin()
    live_rules = json.loads(_run_cmd(cli, "replacements", "list"))
    plan = plan_replacement_sync(
        live_rules, compiled, source, overlay, previously_managed=_load_managed_keys(state_path)
    )

    imported: list[dict[str, str]] = []
    if apply and import_app and plan["preserved_user_entries"]:
        for entry in plan["preserved_user_entries"]:
            add_entry_to_source(
                source_path,
                entry["original"],
                entry["replacement"],
                to_private=bool(options.get("import_to_private", False)),
                overlay_path=resolved_ov,
            )
            imported.append(entry)
        source = load_json(source_path)
        _, overlay = resolve_overlay(source, resolved_ov)
        compiled = build_compiled(source, overlay=overlay)

    prefs = plistlib.loads(_run_cmd("defaults", "export", DOMAIN, "-").encode())
    compiled_path = target_dir / "compiled.json"
    _, modes_changed = build_spokenly_modes_store(
        json.loads(prefs["modes.v2"]),
        compiled,
        compiled_path=compiled_path,
        now=time.time() - APPLE_EPOCH,
    )

    report: dict[str, Any] = {
        "apply": apply,
        "replacements_to_add": len(plan["to_add"]),
        "replacements_to_remove": len(plan["to_remove"]),
        "preserved_user_entries": plan["preserved_user_entries"],
        "imported_app_entries": imported,
        "modes_changed": modes_changed,
        "backup": None,
        "restore_command": None,
    }
    if not apply:
        return report

    target_dir.mkdir(parents=True, exist_ok=True)
    save_json(compiled_path, compiled)

    if plan["changed"] or (update_modes and modes_changed):
        bdir = options.get("backup_dir") or (target_dir / "backups" / f"backup-{int(time.time())}")
        report["backup"] = backup_live_spokenly(bdir)
        report["restore_command"] = f"spokenly-kit restore {shlex.quote(str(bdir))}"

    for orig in plan["to_remove"]:
        _run_cmd(cli, "replacements", "remove", orig)
    for orig, repl in plan["to_add"]:
        _run_cmd(cli, "replacements", "add", orig, repl, "--timing", "before-ai")

    save_json(state_path, {"keys": sorted(compiled["global_replacements"].keys())})

    if update_modes and modes_changed:
        _apply_modes_restart(
            compiled, compiled_path=compiled_path, force_restart=force_restart
        )
    return report


def build_watch_plist(
    source_path: Path,
    overlay_path: Path | None,
    install_dir: Path,
    skill_dirs: list[str],
) -> dict[str, Any]:
    watch_paths = [str(source_path.expanduser().resolve())]
    if overlay_path and overlay_path.expanduser().exists():
        watch_paths.append(str(overlay_path.expanduser().resolve()))
    for d in skill_dirs:
        p = Path(d).expanduser()
        if p.exists():
            watch_paths.append(str(p))
    log = str(install_dir / "sync.log")
    prog = [
        sys.executable,
        "-m",
        "spokenly_kit",
        "sync",
        "--source",
        str(source_path.expanduser().resolve()),
        "--apply",
        "--modes",
        "--import-app-entries",
    ]
    if overlay_path and overlay_path.expanduser().exists():
        prog += ["--overlay", str(overlay_path.expanduser().resolve())]
    return {
        "Label": LAUNCHD_AGENT,
        "ProgramArguments": prog,
        "EnvironmentVariables": {"PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"},
        "WatchPaths": watch_paths,
        "RunAtLoad": True,
        "StandardOutPath": log,
        "StandardErrorPath": log,
    }


def install_watcher(
    source_path: Path,
    *,
    overlay_path: Path | None = None,
    install_dir: Path | None = None,
) -> dict[str, Any]:
    source = load_json(source_path)
    resolved_ov, overlay = resolve_overlay(source, overlay_path)
    compiled = build_compiled(source, overlay=overlay)
    target_dir = install_dir or Path(compiled["install_dir"]).expanduser()
    target_dir.mkdir(parents=True, exist_ok=True)
    save_json(target_dir / "compiled.json", compiled)

    agents_dir = Path.home() / "Library" / "LaunchAgents"
    agents_dir.mkdir(parents=True, exist_ok=True)
    domain = f"gui/{os.getuid()}"

    for old in LEGACY_AGENTS:
        subprocess.run(["launchctl", "bootout", f"{domain}/{old}"], capture_output=True)
        old_plist = agents_dir / f"{old}.plist"
        if old_plist.is_file():
            old_plist.unlink()

    plist_path = agents_dir / f"{LAUNCHD_AGENT}.plist"
    plist_data = build_watch_plist(
        source_path, resolved_ov, target_dir, list(source.get("skill_dirs") or [])
    )
    plist_path.write_bytes(plistlib.dumps(plist_data))
    subprocess.run(["launchctl", "bootout", f"{domain}/{LAUNCHD_AGENT}"], capture_output=True)
    _run_cmd("launchctl", "bootstrap", domain, str(plist_path))
    return {
        "agent": LAUNCHD_AGENT,
        "plist": str(plist_path),
        "watch_paths": plist_data["WatchPaths"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="spokenly-kit.dictionary")
    sub = parser.add_subparsers(dest="command", required=True)
    p_pre = sub.add_parser("prescript")
    p_pre.add_argument("--compiled", type=Path, required=True)
    p_pre.add_argument("--client", default=None)
    p_pre.add_argument("--title", default=None)
    args = parser.parse_args(argv)
    text = sys.stdin.read()
    try:
        compiled = load_json(args.compiled)
        title = args.title
        if args.client is None and title is None:
            title = query_iterm_pane_title()
        text = prescript_transform(text, compiled, client_id=args.client, title=title)
    except Exception:
        pass
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
