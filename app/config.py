"""
Centralised configuration, auth key, and app-state persistence.
All file paths are relative to the working directory (project root).
"""

import json
import os
from pathlib import Path

# Paths anchored to the project root

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DOWNLOADS_DIR = str(ROOT_DIR / "downloads")

# File paths relative to project root

AUTH_KEY_FILE = str(ROOT_DIR / "auth_key.secret")
CONFIG_FILE = str(ROOT_DIR / "config.json")
FAILED_DOWNLOADS_FILE = str(ROOT_DIR / "failed_downloads.json")
LOG_FILE = str(ROOT_DIR / "error.log")

# Defaults

DEFAULT_CONFIG: dict = {
    "auth_enabled": True,
    "download_delay": 5,
    "download_delay_enabled": True,
    "sleep_requests": 6,
    "sleep_requests_enabled": True,
    "output_dir": DEFAULT_DOWNLOADS_DIR,
    "log_file": LOG_FILE,
}

# Config

def load_config() -> dict:
    """Load config.json, falling back to DEFAULT_CONFIG for missing keys.

    Migrates any stale output_dir that points to the user's home directory
    back to DEFAULT_DOWNLOADS_DIR.
    """
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE) as f:
                stored = json.load(f)
            config = {**DEFAULT_CONFIG, **stored}
            # Migrate old default (home dir) to the app's downloads folder
            if config.get("output_dir") == os.path.expanduser("~"):
                config["output_dir"] = DEFAULT_DOWNLOADS_DIR
            return config
        except Exception:
            pass
    return dict(DEFAULT_CONFIG)


def save_config(data: dict) -> None:
    with open(CONFIG_FILE, "w") as f:
        json.dump(data, f, indent=2)


# Auth key

def load_auth_key(filepath: str = AUTH_KEY_FILE) -> str:
    """Return the raw OAuth token from file, or '' if the file doesn't exist."""
    try:
        with open(filepath) as f:
            return f.read().strip()
    except FileNotFoundError:
        return ""


def save_auth_key(key: str, filepath: str = AUTH_KEY_FILE) -> None:
    with open(filepath, "w") as f:
        f.write(key.strip())


# Failed downloads

def load_failed_downloads() -> list[dict]:
    """Return a list of raw dicts from failed_downloads.json."""
    if not os.path.exists(FAILED_DOWNLOADS_FILE):
        return []
    try:
        with open(FAILED_DOWNLOADS_FILE) as f:
            return json.load(f)
    except Exception:
        return []


def save_failed_downloads(items: list) -> None:
    """
    Persist failed DownloadItems to disk.
    Accepts a list of objects with a .to_dict() method or plain dicts.
    """
    data = [
        item.to_dict() if hasattr(item, "to_dict") else item
        for item in items
    ]
    with open(FAILED_DOWNLOADS_FILE, "w") as f:
        json.dump(data, f, indent=2)
