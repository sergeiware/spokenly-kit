"""The Spokenly Before-AI script picks the skill prefix from the pane title."""

import json
import subprocess
import sys

import pytest


@pytest.fixture
def config(tmp_path):
    skill = tmp_path / "skills" / "summary"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("x")
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(
            {
                "prefix_rules": [{"prefix": "@", "title_words": ["gemini"]}],
                "skill_dirs": [str(tmp_path / "skills")],
            }
        )
    )
    return path


def run(text, title, config, *extra):
    return subprocess.run(
        [sys.executable, "-m", "spokenly_kit.prescript", "-c", str(config), "-t", title, *extra],
        input=text,
        capture_output=True,
        text=True,
        check=True,
    ).stdout


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("gemini - myproject", "run @summary, then stop"),
        ("claude - myproject", "run /summary, then stop"),
        ("", "run /summary, then stop"),
    ],
)
def test_given_pane_title_when_rewriting_then_prefix_matches_client(config, title, expected):
    assert run("run /summary, then stop", title, config) == expected


def test_given_paths_and_unknown_names_when_rewriting_then_text_is_kept(config):
    text = "cat /tmp and /summary/notes.md then /unknown"
    assert run(text, "gemini", config) == text


def test_given_unreadable_config_when_rewriting_then_text_is_kept(tmp_path):
    assert run("run /summary", "gemini", tmp_path / "missing.json") == "run /summary"


def test_given_snippet_phrase_when_rewriting_then_line_breaks_are_inserted(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"snippets": {"new line char": "\n"}}))
    assert run("one New Line char two", "", path) == "one \n two"


def test_given_a_mode_with_replacements_when_rewriting_then_only_that_mode_applies_them(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"modes": [{"name": "Notes", "replacements": {"my sig": "Sam"}}]}))
    assert run("my sig", "", path, "-m", "Notes") == "Sam"
    assert run("my sig", "", path) == "my sig"
