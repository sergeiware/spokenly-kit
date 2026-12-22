"""Packaged defaults overlaid with the user's own config file."""

import json
import os
from pathlib import Path

DEFAULTS = Path(__file__).with_name("assets") / "default_config.json"


def user_path():
    override = os.environ.get("SPOKENLY_KIT_CONFIG")
    return Path(override or "~/.config/spokenly-kit/config.json").expanduser()


def read(path):
    return json.loads(Path(path).expanduser().read_text(encoding="utf-8"))


def load(path=None):
    config = read(DEFAULTS)
    if path is None:
        path = user_path()
        if not path.is_file():
            return config
    config.update(read(path))
    return config
