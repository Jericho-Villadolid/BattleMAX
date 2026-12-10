import os
from pathlib import Path
import sys


def config_directory() -> Path:
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA")
        directory = Path(base) if base else Path.home() / "AppData" / "Local"
    elif sys.platform == "darwin":
        directory = Path.home() / "Library" / "Application Support"
    else:
        base = os.environ.get("XDG_CONFIG_HOME")
        directory = Path(base) if base and Path(base).is_absolute() else Path.home() / ".config"
    return directory / "BattleMAX"


def settings_file_path() -> Path:
    return config_directory() / "settings.json"


def genetic_state_path() -> Path:
    return settings_file_path().with_name("genetic_state.json")