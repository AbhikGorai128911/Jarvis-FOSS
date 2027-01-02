"""Persistent TUI settings for Jarvis-FOSS (standard library only)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from jarvis_foss.tui.orb import DEFAULT_ORB_MODE, normalize_orb_mode

#: Default spinner speed level (1 slowest, 10 fastest/current).
DEFAULT_SPINNER_SPEED = 5

#: Default messenger choices stored in settings.json.
DEFAULT_MESSENGER = "ask"
MESSENGER_ASK = "ask"
MESSENGER_SMS = "sms"

#: Local FunctionGemma fallback (off by default, never downloaded).
DEFAULT_LOCAL_MODEL = False

MIN_SPINNER_SPEED = 1
MAX_SPINNER_SPEED = 10

#: Default orb animation stored in settings.json (validated against orb.py).
DEFAULT_ORB_ANIMATION = DEFAULT_ORB_MODE
normalize_orb_animation = normalize_orb_mode

#: Orb play duration (seconds): how long the chosen animation plays before the
#: orb flies to the status bar.  Only the play time changes; shrink (0.4s),
#: flight (0.4s) and the input slide (0.25s) are unaffected.
DEFAULT_ORB_DURATION = 1.0
#: Exactly these stops are offered in the /customize slider.
ORB_DURATION_STOPS = (0.1, 0.3, 0.5, 1.0, 2.0, 3.0, 5.0)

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


def normalize_local_model(value: Any) -> bool:
    """Return a strict boolean for the local-model setting."""
    return value is True


def normalize_orb_duration(value: Any) -> float:
    """Return a valid orb duration stop, falling back to 1s."""
    if isinstance(value, bool):
        return DEFAULT_ORB_DURATION
    if isinstance(value, (int, float)):
        seconds = float(value)
    else:
        try:
            seconds = float(value)
        except (TypeError, ValueError):
            return DEFAULT_ORB_DURATION
    for stop in ORB_DURATION_STOPS:
        if abs(seconds - stop) < 1e-9:
            return stop
    return DEFAULT_ORB_DURATION


def load_settings() -> dict[str, Any]:
    """Load settings, returning defaults if the file is missing or corrupt."""
    path = settings_path()
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError, TypeError, RecursionError):
        return {
            "spinner_speed": DEFAULT_SPINNER_SPEED,
            "orb_animation": DEFAULT_ORB_ANIMATION,
            "orb_duration": DEFAULT_ORB_DURATION,
            "local_model": DEFAULT_LOCAL_MODEL,
        }
    if not isinstance(data, dict):
        return {
            "spinner_speed": DEFAULT_SPINNER_SPEED,
            "orb_animation": DEFAULT_ORB_ANIMATION,
            "orb_duration": DEFAULT_ORB_DURATION,
            "local_model": DEFAULT_LOCAL_MODEL,
        }
    settings = dict(data)
    settings["spinner_speed"] = normalize_spinner_speed(
        settings.get("spinner_speed")
    )
    settings["orb_animation"] = normalize_orb_mode(
        settings.get("orb_animation")
    )
    settings["orb_duration"] = normalize_orb_duration(
        settings.get("orb_duration")
    )
    settings["local_model"] = normalize_local_model(
        settings.get("local_model")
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


def load_local_model() -> bool:
    """Return the saved local-model toggle (off if unset or invalid)."""
    return normalize_local_model(load_settings().get("local_model"))


def load_orb_animation() -> str:
    """Return the saved orb animation (Breathe if unset or invalid)."""
    return normalize_orb_mode(load_settings().get("orb_animation"))


def load_orb_duration() -> float:
    """Return the saved orb play duration (1s if unset or invalid)."""
    return normalize_orb_duration(load_settings().get("orb_duration"))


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


def save_local_model(value: bool) -> str | None:
    """Save the local-model toggle without losing other settings."""
    settings = load_settings()
    settings["local_model"] = normalize_local_model(value)
    return _save_settings(settings)


def save_orb_animation(mode: str) -> str | None:
    """Save the orb animation without losing other settings."""
    normalized = normalize_orb_mode(mode)
    settings = load_settings()
    settings["orb_animation"] = normalized
    return _save_settings(settings)


def save_orb_duration(seconds: float) -> str | None:
    """Save the orb play duration without losing other settings."""
    normalized = normalize_orb_duration(seconds)
    settings = load_settings()
    settings["orb_duration"] = normalized
    return _save_settings(settings)


def save_spinner_speed(level: int) -> str | None:
    """Save the spinner speed level.

    Returns an error message on failure, or ``None`` on success.
    """
    level = normalize_spinner_speed(level)
    settings = load_settings()
    settings["spinner_speed"] = level
    return _save_settings(settings)


__all__ = [
    "DEFAULT_LOCAL_MODEL",
    "DEFAULT_MESSENGER",
    "DEFAULT_ORB_ANIMATION",
    "DEFAULT_ORB_DURATION",
    "DEFAULT_SPINNER_SPEED",
    "MAX_SPINNER_SPEED",
    "MESSENGER_ASK",
    "MESSENGER_SMS",
    "MIN_SPINNER_SPEED",
    "ORB_DURATION_STOPS",
    "SPINNER_SPEED_SECONDS",
    "load_default_messenger",
    "load_local_model",
    "load_orb_animation",
    "load_orb_duration",
    "load_settings",
    "load_spinner_speed",
    "normalize_default_messenger",
    "normalize_local_model",
    "normalize_orb_animation",
    "normalize_orb_duration",
    "normalize_spinner_speed",
    "save_default_messenger",
    "save_local_model",
    "save_orb_animation",
    "save_orb_duration",
    "save_spinner_speed",
    "settings_path",
    "spinner_cycle_seconds",
]
