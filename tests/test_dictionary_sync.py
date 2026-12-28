"""Tests for single-source dictionary compilation, per-client prescript, add, and sync."""

from __future__ import annotations

import json
from pathlib import Path

from spokenly_kit import cli, dictionary


def _sample_source() -> dict:
    return {
        "schema_version": 1,
        "bare_phrases": True,
        "bare_phrase_excludes": ["wind-down"],
        "snippets": {"new line char": "\n"},
        "clients": [
            {"id": "normal", "mode_name": "Default Mode", "prefix": None, "is_default": True},
            {
                "id": "claude",
                "mode_name": "Claude",
                "prefix": "/",
                "apps": ["com.anthropic.claudefordesktop"],
                "websites": ["claude.ai"],
                "title_words": ["claude", "cc"],
                "title_prefixes": ["c-"],
            },
            {
                "id": "codex",
                "mode_name": "Codex",
                "prefix": "$",
                "title_words": ["codex"],
                "title_prefixes": ["cx-"],
            },
            {
                "id": "gemini_agy",
                "mode_name": "Gemini and Antigravity",
                "prefix": "@",
                "apps": ["com.google.antigravity"],
                "websites": ["gemini.google.com"],
                "title_words": ["gemini", "agy"],
                "title_prefixes": ["g-"],
            },
            {
                "id": "chatgpt",
                "mode_name": "ChatGPT",
                "prefix": "@",
                "apps": ["com.openai.chat"],
                "websites": ["chatgpt.com"],
                "title_words": ["chatgpt"],
                "title_prefixes": [],
            },
            {
                "id": "pi",
                "mode_name": None,
                "prefix": "/",
                "title_words": ["pi"],
                "title_prefixes": ["p-"],
            },
        ],
        "terminal_mode": {
            "mode_name": "iTerm2 Terminal",
            "apps": ["com.googlecode.iterm2"],
            "fallback_client": "normal",
        },
        "core_replacements": {
            "work tree": "worktree",
            "slash": "/",
        },
        "skill_aliases": {
            "analysis doc": {"skill": "doc", "suffix": " --kind analysis"},
            "update harness": {"skill": "harness-update"},
        },
    }


def test_build_is_deterministic_and_adapts_every_client_prefix() -> None:
    src = _sample_source()
    ov = {"schema_version": 1, "replacements": {"my term": "MyTerm"}}
    skills = ["save-state", "harness-update", "doc", "wind-down"]
    c1 = dictionary.build_compiled(src, overlay=ov, skill_names_override=skills)
    c2 = dictionary.build_compiled(src, overlay=ov, skill_names_override=skills)
    assert json.dumps(c1, sort_keys=True) == json.dumps(c2, sort_keys=True)

    assert c1["global_replacements"]["work tree"] == "worktree"
    assert c1["global_replacements"]["my term"] == "MyTerm"
    assert not any(v.startswith("/") and len(v) > 1 for v in c1["global_replacements"].values())

    assert c1["clients"]["normal"]["skill_replacements"] == {}
    assert c1["clients"]["claude"]["skill_replacements"]["save state"] == "/save-state"
    assert c1["clients"]["codex"]["skill_replacements"]["save state"] == "$save-state"
    assert c1["clients"]["codex"]["skill_replacements"]["analysis doc"] == "$doc --kind analysis"
    assert c1["clients"]["gemini_agy"]["skill_replacements"]["save state"] == "@save-state"
    assert c1["clients"]["chatgpt"]["skill_replacements"]["update harness"] == "@harness-update"
    assert "wind down" not in c1["clients"]["claude"]["skill_replacements"]
    assert c1["clients"]["claude"]["skill_replacements"]["wind down skill"] == "/wind-down"


def test_prescript_handles_modes_and_tmux_session_prefixes() -> None:
    compiled = dictionary.build_compiled(
        _sample_source(), skill_names_override=["save-state", "doc", "harness-update"]
    )
    text = "run save state and analysis doc in /tmp/foo new line char ok"
    assert (
        dictionary.prescript_transform(text, compiled, client_id="normal")
        == "run save state and analysis doc in /tmp/foo \n ok"
    )
    assert (
        dictionary.prescript_transform(text, compiled, client_id="claude")
        == "run /save-state and /doc --kind analysis in /tmp/foo \n ok"
    )
    assert (
        dictionary.prescript_transform(text, compiled, client_id="codex")
        == "run $save-state and $doc --kind analysis in /tmp/foo \n ok"
    )
    assert (
        dictionary.prescript_transform(text, compiled, client_id="gemini_agy")
        == "run @save-state and @doc --kind analysis in /tmp/foo \n ok"
    )

    assert dictionary.resolve_client_for_title("c-demo-session", compiled) == "claude"
    assert dictionary.resolve_client_for_title("cx-demo-session", compiled) == "codex"
    assert dictionary.resolve_client_for_title("g-demo-session", compiled) == "gemini_agy"
    assert dictionary.resolve_client_for_title("p-demo-session", compiled) == "pi"
    assert dictionary.resolve_client_for_title("plain-shell", compiled) == "normal"

    assert (
        dictionary.prescript_transform("run /save-state on /tmp/a", compiled, title="cx-demo")
        == "run $save-state on /tmp/a"
    )
    assert (
        dictionary.prescript_transform("run /save-state on /tmp/a", compiled, title="g-demo")
        == "run @save-state on /tmp/a"
    )


def test_add_command_writes_source_and_private_overlay(tmp_path: Path) -> None:
    src_path = tmp_path / "dictionary.json"
    ov_path = tmp_path / "private_overlay.json"
    src_data = _sample_source()
    src_data["private_overlay_path"] = str(ov_path)
    dictionary.save_json(src_path, src_data)

    rc = cli.main(["add", "heard phrase", "RightWord", "--source", str(src_path), "--no-sync"])
    assert rc == 0
    updated = dictionary.load_json(src_path)
    assert updated["core_replacements"]["heard phrase"] == "RightWord"

    rc2 = cli.main(
        [
            "add",
            "ship it",
            "merge",
            "--skill",
            "--source",
            str(src_path),
            "--no-sync",
        ]
    )
    assert rc2 == 0
    updated2 = dictionary.load_json(src_path)
    assert updated2["skill_aliases"]["ship it"] == {"skill": "merge"}

    rc3 = cli.main(
        [
            "add",
            "my mail",
            "user@example.com",
            "--private",
            "--source",
            str(src_path),
            "--no-sync",
        ]
    )
    assert rc3 == 0
    ov_saved = dictionary.load_json(ov_path)
    assert ov_saved["replacements"]["my mail"] == "user@example.com"


def test_sync_plan_preserves_user_entries_and_modes_are_idempotent(tmp_path: Path) -> None:
    src = _sample_source()
    compiled = dictionary.build_compiled(src, skill_names_override=["save-state"])
    live = [
        {"original": "work tree", "replacement": "worktree"},
        {"original": "save state skill", "replacement": "/save-state"},
        {"original": "added in app", "replacement": "AddedInApp"},
    ]
    plan = dictionary.plan_replacement_sync(live, compiled, src, None)
    assert "save state skill" in plan["to_remove"]
    assert "added in app" not in plan["to_remove"]
    assert plan["preserved_user_entries"] == [
        {"original": "added in app", "replacement": "AddedInApp"}
    ]

    store = {
        "dirty": False,
        "envelope": {
            "orderUpdatedAt": 0,
            "items": [
                {
                    "updatedAt": 0,
                    "value": {
                        "id": "DEFAULT",
                        "name": "Default Mode",
                        "preScript": "old",
                        "websites": [],
                        "appBundleIdentifiers": [],
                        "prompt": "old",
                    },
                }
            ],
        },
    }
    compiled_p = tmp_path / "compiled.json"
    m1, changed1 = dictionary.build_spokenly_modes_store(
        store, compiled, compiled_path=compiled_p, now=10.0
    )
    assert changed1 is True
    names = [it["value"]["name"] for it in m1["envelope"]["items"]]
    assert names == [
        "Default Mode",
        "Claude",
        "Codex",
        "Gemini and Antigravity",
        "ChatGPT",
        "iTerm2 Terminal",
    ]
    m2, changed2 = dictionary.build_spokenly_modes_store(
        m1, compiled, compiled_path=compiled_p, now=20.0
    )
    assert changed2 is False
    assert m2 == m1
