"""Persistent TUI settings for Jarvis-FOSS (standard library only)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

#: Default spinner speed level (1 slowest, 10 fastest/current).
DEFAULT_SPINNER_SPEED = 5

#: Default messenger choices stored in settings.json.
DEFAULT_MESSENGER = "ask"
MESSENGER_ASK = "ask"
MESSENGER_SMS = "sms"

MIN_SPINNER_SPEED = 1
MAX_SPINNER_SPEED = 10

#: Seconds per full left-right-left spinner cycle for each speed level.
SPINNER_SPEED_SECONDS = {
    1: 6.0,
    2: 5.4,
    3: 4.8,
    4: 4.2,
    5: 3.6,
    6: 3.2,
    7: 2.8,
    8: 2.4,
    9: 2.0,
    10: 1.6,
}


def settings_path() -> Path:
    """Return the settings file path, respecting XDG_CONFIG_HOME."""
    xdg_config_home = os.environ.get("XDG_CONFIG_HOME")
    if xdg_config_home:
        base = Path(xdg_config_home)
    else:
        base = Path.home() / ".config"
    return base / "jarvis-foss" / "settings.json"


def normalize_spinner_speed(value: Any) -> int:
    """Return a valid spinner speed level, falling back to the default."""
    if isinstance(value, bool) or not isinstance(value, int):
        return DEFAULT_SPINNER_SPEED
    if MIN_SPINNER_SPEED <= value <= MAX_SPINNER_SPEED:
        return value
    return DEFAULT_SPINNER_SPEED


def spinner_cycle_seconds(level: int) -> float:
    """Return the cycle duration in seconds for a speed level."""
    return SPINNER_SPEED_SECONDS[normalize_spinner_speed(level)]


def normalize_default_messenger(value: Any) -> str:
    """Return a valid saved default messenger (WhatsApp is not selectable)."""
    if value == MESSENGER_SMS:
        return MESSENGER_SMS
    return MESSENGER_ASK


def load_settings() -> dict[str, Any]:
    """Load settings, returning defaults if the file is missing or corrupt."""
    path = settings_path()
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError, TypeError, RecursionError):
        return {"spinner_speed": DEFAULT_SPINNER_SPEED}
    if not isinstance(data, dict):
        return {"spinner_speed": DEFAULT_SPINNER_SPEED}
    settings = dict(data)
    settings["spinner_speed"] = normalize_spinner_speed(
        settings.get("spinner_speed")
    )
    if "default_messenger" in settings:
        settings["default_messenger"] = normalize_default_messenger(
            settings.get("default_messenger")
        )
    return settings


def load_default_messenger() -> str:
    """Return the saved default messenger (ask every time if unset)."""
    return normalize_default_messenger(
        load_settings().get("default_messenger")
    )


def _save_settings(settings: dict[str, Any]) -> str | None:
    """Write settings to disk, returning an error string on failure."""
    path = settings_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as handle:
            json.dump(settings, handle, indent=2, sort_keys=True)
            handle.write("\n")
    except (OSError, TypeError, ValueError) as exc:
        return f"Could not save settings: {exc}"
    return None


def save_default_messenger(value: str) -> str | None:
    """Save the default messenger without losing other settings."""
    messenger = normalize_default_messenger(value)
    settings = load_settings()
    settings["default_messenger"] = messenger
    return _save_settings(settings)


def load_spinner_speed() -> int:
    """Return the saved spinner speed level (default 5 if unusable)."""
    return int(load_settings()["spinner_speed"])


def save_spinner_speed(level: int) -> str | None:
    """Save the spinner speed level.

    Returns an error message on failure, or ``None`` on success.
    """
    level = normalize_spinner_speed(level)
    settings = load_settings()
    settings["spinner_speed"] = level
    return _save_settings(settings)


__all__ = [
    "DEFAULT_MESSENGER",
    "DEFAULT_SPINNER_SPEED",
    "MAX_SPINNER_SPEED",
    "MESSENGER_ASK",
    "MESSENGER_SMS",
    "MIN_SPINNER_SPEED",
    "SPINNER_SPEED_SECONDS",
    "load_default_messenger",
    "load_settings",
    "load_spinner_speed",
    "normalize_default_messenger",
    "normalize_spinner_speed",
    "save_default_messenger",
    "save_spinner_speed",
    "settings_path",
    "spinner_cycle_seconds",
]
