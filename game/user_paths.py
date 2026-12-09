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
