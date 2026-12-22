import json
from pathlib import Path

from spokenly_kit import cli, config, sync


def test_given_skills_when_building_rules_then_each_gets_triggers_and_existing_are_kept():
    rules = sync.spoken_rules(
        {"next", "exit-goal", "to-review"},
        ["next skill"],
        bare_phrases=True,
        bare_excludes=["to-review"],
    )
    assert ("exit goal", "/exit-goal") in rules
    assert ("to review", "/to-review") not in rules
    assert [r for r in rules if r[1] == "/next"] == [("slash next", "/next")]


def test_given_default_settings_when_building_rules_then_no_plain_words_become_triggers():
    rules = sync.spoken_rules({"quality-check"}, [])
    assert [phrase for phrase, _ in rules] == ["quality check skill", "slash quality check"]


def test_given_modes_when_building_twice_then_not_duplicated_and_replacements_select_mode():
    store = {"envelope": {"items": [{"value": {"name": "Default", "shortcut": {}}}]}}
    setup = {
        "default_mode_title": "",
        "modes": [
            {"name": "Web", "title": "gemini", "websites": ["example.com"]},
            {"name": "My Notes", "title": None, "replacements": {"a": "b"}},
        ],
    }
    once = sync.build_modes(store, setup, 1.0)
    twice = sync.build_modes(once, setup, 2.0)
    values = [item["value"] for item in twice["envelope"]["items"]]
    assert [v["name"] for v in values] == ["Default", "Web", "My Notes"]
    assert values[0]["preScript"].endswith("spokenly_kit.prescript -t ''")
    assert values[1]["preScript"].endswith("-t gemini")
    assert values[2]["preScript"].endswith("-m 'My Notes'")
    assert "shortcut" not in values[1]


def test_given_user_config_when_loading_then_its_keys_replace_the_defaults(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"bare_phrases": True}))
    monkeypatch.setenv("SPOKENLY_KIT_CONFIG", str(path))
    loaded = config.load()
    assert loaded["bare_phrases"] is True
    assert loaded["default_prefix"] == "/"


def test_given_shell_rc_when_adding_titles_twice_then_it_is_sourced_once(tmp_path):
    rc = tmp_path / "rc"
    rc.write_text("export A=1")
    cli.main(["title-panes", "-s", str(rc)])
    cli.main(["title-panes", "-s", str(rc)])
    lines = rc.read_text().splitlines()
    assert lines[0] == "export A=1" and len(lines) == 2
    assert Path(lines[1].split('"')[1]).is_file()


def test_given_a_skill_without_a_trigger_when_verifying_then_it_and_missing_modes_are_listed():
    rules = [{"original": "Slash Exit Goal", "replacement": "/exit-goal"}]
    store = {"envelope": {"items": [{"value": {"name": "Web"}}]}}
    assert cli.missing_triggers({"exit-goal", "next"}, rules) == ["next"]
    assert cli.missing_modes({"modes": [{"name": "Web"}, {"name": "iTerm2"}]}, store) == ["iTerm2"]


def test_given_skill_folders_when_building_the_watcher_then_it_reruns_add_skills():
    plist = sync.watch_plist({"skill_dirs": ["/opt/s"]}, "/opt/log")
    assert plist["WatchPaths"] == [str(Path("/opt/s"))]
    assert plist["ProgramArguments"][1:] == ["-m", "spokenly_kit", "add-skills"]
