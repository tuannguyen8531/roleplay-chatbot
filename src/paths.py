"""Shared paths anchored to this checkout rather than the working directory."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = Path(__file__).resolve().parent / "configs"
CHARACTER_SEED_PATH = CONFIG_DIR / "characters.json"
RUNTIME_DIR = PROJECT_ROOT / "runtime"
LOG_DIR = RUNTIME_DIR / "logs"
SETTINGS_PATH = RUNTIME_DIR / "settings.json"
WEB_DIR = PROJECT_ROOT / "web"
