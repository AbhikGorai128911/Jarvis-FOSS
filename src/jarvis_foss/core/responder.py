"""Single place for all user-facing wording (responses and errors).

Pure standard library; no Termux or Textual imports.
"""

from __future__ import annotations

import math
import textwrap
from typing import Any

from jarvis_foss.core.envelope import ERROR_CODES, Response
from jarvis_foss.core.parser import VOLUME_STREAMS


# ---------------------------------------------------------------------------
# Conversation prompts (follow-ups and typo confirmation)
# ---------------------------------------------------------------------------

FOLLOWUP_MESSAGES = {
    "volume": "What volume level?",
    "brightness": "What brightness (0-255)?",
    "torch": "On or off?",
}

FUZZY_CONFIRMATION_TEMPLATE = "Did you mean: {command}?"
MODEL_CONFIRMATION_TEMPLATE = "{command}? (y/n)"
CANCELLED_MESSAGE = "Cancelled."
SMS_MESSAGE_PROMPT = "What should I say?"
WHATSAPP_UNAVAILABLE = "WhatsApp isn't available yet. It needs internet."


def followup_prompt(kind: str) -> str:
    """Return the follow-up question for a missing-argument command."""
    return FOLLOWUP_MESSAGES.get(kind, "")


def format_fuzzy_confirmation(command: str) -> str:
    """Return the confirmation question for a typo-corrected command."""
    return FUZZY_CONFIRMATION_TEMPLATE.format(command=command)


def format_model_confirmation(command: str) -> str:
    """Return the yes/no confirmation for a local-model action."""
    return MODEL_CONFIRMATION_TEMPLATE.format(command=command)


def _on_off(value: Any) -> str:
    return "on" if bool(value) else "off"


def _int_value(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def describe_model_action(intent: str, args: dict[str, Any] | None) -> str:
    """Describe a validated local-model action in plain user-facing words."""
    data = args if isinstance(args, dict) else {}
    if intent == "torch.set":
        return f"Turn the torch {_on_off(data.get('enabled'))}"
    if intent == "clipboard.set":
        text = str(data.get("text", "")).strip()
        if text:
            return f'Copy "{text}" to the clipboard'
        return "Set the clipboard"
    if intent == "volume.set":
        stream = str(data.get("stream", "volume"))
        return f"Set {stream} volume to {_int_value(data.get('level'))}"
    if intent == "brightness.set":
        return f"Set brightness to {_int_value(data.get('level'))}"
    if intent == "vibrate":
        seconds = _int_value(data.get("seconds", 1), 1)
        unit = "second" if seconds == 1 else "seconds"
        return f"Vibrate for {seconds} {unit}"
    if intent == "toast.show":
        return f"Show toast: {str(data.get('text', '')).strip()}"
    if intent == "notification.show":
        return f"Show notification: {str(data.get('text', '')).strip()}"
    if intent == "speech.say":
        return f"Speak: {str(data.get('text', '')).strip()}"
    if intent == "speech.listen":
        return "Start listening for speech"
    if intent == "photo.take":
        camera = str(data.get("camera", "back"))
        return f"Take a photo with the {camera} camera"
    if intent == "record.start":
        return "Start recording audio"
    if intent == "record.stop":
        return "Stop recording audio"
    if intent == "media.play":
        return f"Play {str(data.get('path', '')).strip()}"
    if intent == "media.pause":
        return "Pause media"
    if intent == "media.resume":
        return "Resume media"
    if intent == "media.stop":
        return "Stop media"
    if intent == "file.share":
        return f"Share {str(data.get('path', '')).strip()}"
    if intent == "file.open":
        return f"Open {str(data.get('path', '')).strip()}"
    if intent == "file.scan":
        return f"Scan {str(data.get('path', '')).strip()}"
    if intent == "file.pick":
        name = str(data.get("name", "")).strip()
        return f"Pick file {name}" if name else "Pick a file"
    if intent == "dialog.ask":
        return f"Show dialog: {str(data.get('question', '')).strip()}"
    if intent == "wake.set":
        return f"Turn the wake lock {_on_off(data.get('enabled'))}"
    if intent == "wifi.set":
        return f"Turn Wi-Fi {_on_off(data.get('enabled'))}"
    if intent == "fingerprint.auth":
        return "Verify your fingerprint"
    fallback = intent.replace(".", " ").replace("_", " ").strip()
    return f"Run {fallback}" if fallback else "Run command"


def format_cancelled() -> str:
    """Return the short acknowledgement after dropping a pending prompt."""
    return CANCELLED_MESSAGE


def format_sms_sent(name: str) -> str:
    """Return the success line after handing an SMS to the phone."""
    label = str(name).strip()
    if label:
        return f"SMS to {label} handed to phone. Check Messages."
    return "SMS handed to phone. Check Messages."


# ---------------------------------------------------------------------------
# Parse errors
# ---------------------------------------------------------------------------

def format_parse_error(exc: Any) -> str:
    """Return the exact legacy wording for a ParseError."""
    ctx = getattr(exc, "context", {}) or {}
    kind = ctx.get("kind")

    if kind == "empty":
        return "Empty command. Type /help to see available commands."
    if kind == "unknown_command":
        return (
            f"Unknown command: '{ctx.get('command', '')}'. "
            "Type /help to see available commands."
        )
    if kind == "camera_usage":
        return "Usage: camera info"
    if kind == "audio_usage":
        return "Usage: audio info"
    if kind == "wifi_scan_usage":
        return "Usage: wifi scan"
    if kind == "sensor_usage":
        return "Usage: sensors"
    if kind == "network_usage":
        return "Usage: network"
    if kind == "clip_usage":
        return "Usage: clip get | clip set <text>"
    if kind == "clip_get_usage":
        return "Usage: clip get"
    if kind == "clip_set_usage":
        return "Usage: clip set <text>"
    if kind == "volume_usage":
        return "Usage: volume <stream> <level>"
    if kind == "invalid_volume_level":
        return (
            f"Invalid volume level '{ctx.get('value', '')}'. "
            "Must be an integer."
        )
    if kind == "volume_negative":
        return f"Volume level {ctx.get('level', 0)} must be >= 0."
    if kind == "invalid_stream":
        return (
            f"Invalid stream '{ctx.get('stream', '')}'. Valid streams: "
            + ", ".join(VOLUME_STREAMS)
        )
    if kind == "brightness_usage":
        return "Usage: brightness <0-255>"
    if kind == "invalid_brightness":
        return f"Invalid brightness '{ctx.get('value', '')}'. Must be 0-255."
    if kind == "brightness_range":
        return (
            f"Brightness {ctx.get('level', 0)} must be between 0 and 255."
        )
    if kind == "usage_command":
        return f"Usage: {ctx.get('command', '')}"
    if kind == "notifications_usage":
        return "Usage: notifications"
    if kind == "vibrate_usage":
        return "Usage: vibrate [seconds]"
    if kind == "invalid_vibrate":
        return (
            f"Invalid vibrate duration '{ctx.get('value', '')}'. "
            "Must be 1-10 seconds."
        )
    if kind == "vibrate_range":
        return (
            f"Vibrate duration {ctx.get('seconds', 0)} "
            "must be between 1 and 10 seconds."
        )
    if kind == "usage_text":
        return f"Usage: {ctx.get('command', '')} <text>"
    if kind == "battery_usage":
        return "Usage: battery"
    if kind == "torch_usage":
        return "Usage: torch on | torch off"
    if kind == "wake_usage":
        return "Usage: wake on | wake off"
    if kind == "fingerprint_usage":
        return "Usage: fingerprint"
    if kind == "scan_usage":
        return "Usage: scan <file>"
    if kind == "pick_usage":
        return "Usage: pick [name]"
    if kind == "contacts_usage":
        return "Usage: contacts [name]"
    if kind == "call_usage":
        return "Usage: call <name or number>"
    if kind == "sms_usage":
        return "Usage: sms <name or number> [message]"
    if kind == "message_usage":
        return "Usage: message <name or number> [message]"
    if kind == "whatsapp_usage":
        return "Usage: whatsapp <name or number> [message]"
    if kind == "invalid_phone_number":
        return "Invalid phone number: *, # and commas are not allowed."
    if kind == "pick_invalid_name":
        return (
            f"Invalid pick name '{ctx.get('name', '')}': "
            "must not contain '/' or '..'."
        )
    if kind == "photo_usage":
        return "Usage: photo front | photo back"
    if kind == "record_usage":
        return "Usage: record start | record stop"
    if kind == "play_usage":
        return "Usage: play <file>"
    if kind == "play_reserved":
        return (
            "Usage: play <file> | media pause | media resume | media stop"
        )
    if kind == "media_usage":
        return "Usage: media pause | media resume | media stop"
    if kind == "media_extra":
        return f"Usage: media {ctx.get('sub', '')} (no file needed)"
    if kind == "listen_usage":
        return "Usage: listen"
    if kind == "share_usage":
        return "Usage: share <file>"
    if kind == "open_usage":
        return "Usage: open <file>"
    if kind == "dialog_usage":
        return "Usage: dialog <question>"
    if kind == "noop":
        return "Okay, doing nothing."
    if kind == "query_torch":
        return "I can't check the torch state."
    if kind == "query_volume":
        return "I can't check the volume state."
    if kind == "query_battery":
        return "I can't check the battery state."
    if kind == "query_brightness":
        return "I can't check the brightness state."
    if kind == "query_vibrate":
        return "I can't check the vibration state."
    if kind == "query_wifi":
        return "I can't check the Wi-Fi state."
    if kind == "query_location":
        return "I can't check the location state."
    if kind == "query_photo":
        return "I can't check the camera state."
    if kind == "query_record":
        return "I can't check the recording state."
    if kind == "query_media":
        return "I can't check the media state."
    if kind == "query_listen":
        return "I can't check the listening state."
    if kind == "query_wake":
        return "I can't check the wake lock state."
    if kind == "query_fingerprint":
        return "I can't check the fingerprint state."
    if kind == "query_scan":
        return "I can't check the scan state."
    if kind == "query_pick":
        return "I can't check the file picker state."
    if kind == "query_call":
        return "I can't check the call state."
    if kind == "query_sms":
        return "I can't check the message state."
    if kind == "percent_range":
        return (
            f"Percentage {ctx.get('value', 0)} must be between 0 and 100."
        )
    return str(
        getattr(exc, "details", None)
        or getattr(exc, "raw_message", "")
        or getattr(exc, "code", "")
        or ""
    )


# ---------------------------------------------------------------------------
# Platform errors
# ---------------------------------------------------------------------------

def format_platform_error(exc: Any) -> str:
    """Return the exact legacy wording for a PlatformError."""
    details = getattr(exc, "details", None)
    details = details if isinstance(details, dict) else {}
    kind = details.get("kind")

    if kind == "missing_tools":
        missing = details.get("missing", [])
        return (
            "Termux:API tooling is not available on this device.\n"
            "Install both:\n"
            "  1. The Termux:API Android app (from F-Droid or GitHub), and\n"
            "  2. The termux-api package inside Termux: pkg install termux-api\n\n"
            f"Missing binaries: {', '.join(str(x) for x in missing)}"
        )
    if kind == "timeout":
        timeout = details.get("timeout", 10.0)
        command = details.get("command", "")
        return (
            f"Termux:API command timed out after {timeout:.0f}s: {command}\n"
            "Check BOTH:\n"
            "  1. The termux-api package is installed (pkg install termux-api), and\n"
            "  2. The Termux:API Android app is running/enabled.\n\n"
            "If this keeps happening, open Termux:API once and grant it permission."
        )
    if kind == "command_failed":
        return (
            f"Termux:API command failed ({details.get('returncode', 0)}): "
            f"{details.get('command', '')}\n{details.get('detail', '')}"
        )
    if kind == "invalid_json":
        return (
            f"Termux:API returned invalid JSON from "
            f"{details.get('command', '')}: {details.get('text', '')!r}"
        )
    if kind == "json_error":
        return (
            f"Termux:API error from {details.get('command', '')}: "
            f"{details.get('error', '')}"
        )
    if kind == "photo_empty":
        return (
            f"Photo saved to {details.get('path', '')} "
            "but file is empty or missing"
        )
    if kind == "record_still_active":
        return "Recording stop failed: recording still active"
    if kind == "invalid_record_action":
        return f"Invalid record action: {details.get('action', '')}"
    if kind == "file_not_found":
        return f"File not found: {details.get('path', '')}"
    if kind == "fingerprint_failed":
        return "failed or cancelled"
    if kind == "pick_timeout":
        return "No file picked."
    if kind == "unexpected":
        return f"Recording error: {details.get('detail', '')}"
    raw = getattr(exc, "raw_message", None)
    if raw is not None:
        return str(raw)
    message = getattr(exc, "message", None)
    if message is not None:
        return str(message)
    return ""


def build_platform_error(exc: Any) -> dict[str, Any]:
    code = getattr(exc, "code", "failed")
    if code not in ERROR_CODES:
        code = "failed"
    hint = getattr(exc, "hint", None)
    return {
        "code": code,
        "message": format_platform_error(exc),
        "hint": hint,
    }


def build_parse_error(exc: Any) -> dict[str, Any]:
    code = getattr(exc, "code", "invalid_argument")
    if code not in ERROR_CODES:
        code = "invalid_argument"
    return {
        "code": code,
        "message": format_parse_error(exc),
        "hint": None,
    }


def build_error(code: str, message: str, hint: str | None = None) -> dict[str, Any]:
    if code not in ERROR_CODES:
        code = "failed"
    return {"code": code, "message": message, "hint": hint}


def build_invalid_request_error(reason: str) -> dict[str, Any]:
    return build_error("unknown_request", f"Invalid request: {reason}")


def build_unexpected_error(intent: str, exc: Exception) -> dict[str, Any]:
    if intent.startswith("record."):
        return build_error("failed", f"Recording error: {exc}")
    return build_error("failed", str(exc))


def build_volume_max_error(stream: str) -> dict[str, Any]:
    return build_error(
        "failed",
        f"Could not read max volume for stream '{stream}'.",
    )


# ---------------------------------------------------------------------------
# Success responses
# ---------------------------------------------------------------------------

def _as_dict(data: Any) -> dict[str, Any]:
    if isinstance(data, dict):
        return data
    try:
        from dataclasses import asdict, is_dataclass

        if is_dataclass(data) and not isinstance(data, type):
            return asdict(data)
    except Exception:
        pass
    return {}


def _battery_detail(data: Any) -> str:
    if isinstance(data, dict):
        info = data
    else:
        info = _as_dict(data)
    percentage = info.get("percentage", 0)
    status = info.get("status", "UNKNOWN")
    parts = [f"Battery: {percentage}% ({status})"]
    temperature = info.get("temperature")
    if temperature is not None:
        parts.append(f"Temp: {float(temperature):.1f}°C")
    health = info.get("health")
    if health:
        parts.append(f"Health: {health}")
    return " | ".join(parts)


_AUDIO_LABELS = {
    "PROPERTY_OUTPUT_SAMPLE_RATE": "Sample rate",
    "PROPERTY_OUTPUT_FRAMES_PER_BUFFER": "Frames/buffer",
    "PROPERTY_OUTPUT_SUPPORTED_AUDIO_FORMATS": "Audio formats",
    "AUDIOTRACK_SAMPLE_RATE": "Track rate",
    "AUDIOTRACK_BUFFER_SIZE_IN_FRAMES": "Track buffer",
    "AUDIOTRACK_SAMPLE_RATE_LOW_LATENCY": "Low-latency rate",
    "AUDIOTRACK_BUFFER_SIZE_IN_FRAMES_LOW_LATENCY": "Low-latency buffer",
    "BLUETOOTH_A2DP_IS_ON": "Bluetooth A2DP",
    "BLUETOOTH_SCO_IS_ON": "Bluetooth SCO",
    "WIREDHEADSET_IS_CONNECTED": "Wired headset",
    "SPEAKERPHONE_IS_ON": "Speakerphone",
}


def _yes_no(value: Any) -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (int, float)):
        return "yes" if value else "no"
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in ("true", "1", "yes", "on", "enabled"):
            return "yes"
        if lowered in ("false", "0", "no", "off", "disabled"):
            return "no"
    if value is None:
        return "unknown"
    return str(value)


def _value_text(value: Any) -> str:
    if isinstance(value, bool):
        return _yes_no(value)
    if value is None:
        return "unknown"
    return str(value)


def _render_cameras(data: Any) -> str:
    cameras = data.get("cameras", []) if isinstance(data, dict) else data
    if not isinstance(cameras, (list, tuple)) or not cameras:
        return "No cameras found."
    lines = []
    for entry in cameras:
        if not isinstance(entry, dict):
            continue
        cam_id = entry.get("id", "?")
        facing = entry.get("facing", "unknown")
        width = entry.get("width")
        height = entry.get("height")
        if width is not None and height is not None:
            line = f"Camera {cam_id}: {facing}, {width}x{height}"
        else:
            line = f"Camera {cam_id}: {facing}"
        lines.append(line)
    return "\n".join(lines) if lines else "No cameras found."


def _render_audio(data: Any) -> str:
    if not isinstance(data, dict) or not data:
        return "No audio info."
    lines = []
    for key, value in data.items():
        label = _AUDIO_LABELS.get(
            str(key), str(key).replace("_", " ").strip().capitalize()
        )
        lines.append(f"{label}: {_value_text(value)}")
    return "\n".join(lines)


def _render_wifi_scan(data: Any) -> str:
    networks = data.get("networks", []) if isinstance(data, dict) else data
    if not isinstance(networks, (list, tuple)):
        networks = []
    cleaned = []
    for entry in networks:
        if not isinstance(entry, dict):
            continue
        raw_ssid = entry.get("ssid")
        ssid = str(raw_ssid).strip() if raw_ssid is not None else ""
        if not ssid or ssid.lower() == "<unknown ssid>":
            ssid = "(hidden)"
        raw_signal = entry.get("signal", entry.get("rssi"))
        try:
            signal = int(raw_signal)
        except (TypeError, ValueError):
            signal = None
        secured = bool(entry.get("secured", False))
        cleaned.append(
            {
                "ssid": ssid,
                "signal": signal,
                "secured": secured,
            }
        )
    cleaned.sort(
        key=lambda item: (
            item["signal"] if item["signal"] is not None else -999
        ),
        reverse=True,
    )
    if not cleaned:
        return "No Wi-Fi networks found."
    lines = []
    for network in cleaned[:10]:
        signal_text = (
            f"{network['signal']} dBm"
            if network["signal"] is not None
            else "? dBm"
        )
        security = "secured" if network["secured"] else "open"
        lines.append(network["ssid"])
        lines.append(f"  {signal_text}, {security}")
    return "\n".join(lines)


def _render_sensors(data: Any) -> str:
    sensors = data.get("sensors", []) if isinstance(data, dict) else data
    if not isinstance(sensors, (list, tuple)) or not sensors:
        return "No sensors found."
    return "\n".join(f"- {sensor}" for sensor in sensors)


_COMPASS_DIRECTIONS = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")


def _sensor_reading_values(data: Any) -> list[float]:
    info = _as_dict(data)
    raw = info.get("values")
    if not isinstance(raw, (list, tuple)):
        return []
    values: list[float] = []
    for item in raw:
        try:
            values.append(float(item))
        except (TypeError, ValueError):
            return []
    return values


def _format_compact_number(value: float) -> str:
    if value == int(value):
        return str(int(value))
    return f"{value:.6f}".rstrip("0").rstrip(".")


def _render_sensor_light(data: Any) -> str:
    values = _sensor_reading_values(data)
    if not values:
        return "No reading from light sensor."
    return f"Light: {_format_compact_number(values[0])} lux"



def _render_sensor_compass(data: Any) -> str:
    values = _sensor_reading_values(data)
    if not values:
        return "No reading from compass sensor."
    heading = values[0] % 360
    # Round to a whole number and wrap again so 359.6 shows 0, never 360.
    whole_heading = int(heading + 0.5) % 360
    index = int(((whole_heading + 22.5) % 360) // 45)
    direction = _COMPASS_DIRECTIONS[index]
    return f"Heading: {whole_heading}° ({direction})"


def _render_sensor_accelerometer(data: Any) -> str:
    values = _sensor_reading_values(data)
    if len(values) < 3:
        return "No reading from accelerometer sensor."
    return "\n".join(
        (
            f"x: {values[0]:.2f} m/s²",
            f"y: {values[1]:.2f} m/s²",
            f"z: {values[2]:.2f} m/s²",
        )
    )


def _render_sensor_magnetometer(data: Any) -> str:
    values = _sensor_reading_values(data)
    if len(values) < 3:
        return "No reading from magnetometer sensor."
    x, y, z = values[0], values[1], values[2]
    total = math.sqrt(x * x + y * y + z * z)
    return "\n".join(
        (
            f"x: {x:.1f} µT",
            f"y: {y:.1f} µT",
            f"z: {z:.1f} µT",
            f"total: {total:.1f} µT",
        )
    )


def _contact_entries(data: Any) -> list[tuple[str, str]]:
    contacts = data.get("contacts", []) if isinstance(data, dict) else data
    if not isinstance(contacts, (list, tuple)):
        return []
    entries: list[tuple[str, str]] = []
    for entry in contacts:
        if not isinstance(entry, dict):
            continue
        name = entry.get("name", "")
        number = entry.get("number", "")
        entries.append(
            ("" if name is None else str(name), "" if number is None else str(number))
        )
    return entries


def _render_contacts_list(data: Any) -> str:
    contacts = _contact_entries(data)
    if not contacts:
        return "No contacts found."
    lines = [f"Contacts ({len(contacts)}):"]
    lines.extend(name for name, _number in contacts)
    return "\n".join(lines)


def _render_contacts_find(data: Any) -> str:
    contacts = _contact_entries(data)
    if not contacts:
        return "No contacts found."
    return "\n".join(f"{name}: {number}" for name, number in contacts)


def _wrap_line(line: str) -> list[str]:
    """Wrap a line to 40 columns without truncating it (never "…")."""
    return textwrap.wrap(line, width=40) or [""]


def _render_notifications_list(data: Any) -> str:
    notifications = (
        data.get("notifications", []) if isinstance(data, dict) else data
    )
    if not isinstance(notifications, (list, tuple)):
        return "No notifications."
    entries: list[list[str]] = []
    for entry in notifications:
        if not isinstance(entry, dict):
            continue
        app = entry.get("app")
        app = "" if app is None else str(app)
        title = entry.get("title")
        title = "" if title is None else str(title)
        content = entry.get("content")
        content = "" if content is None else str(content)
        # Skip empty entries: no title and no content.
        if not title and not content:
            continue
        when = entry.get("when")
        block = [app] if app else ["Unknown"]
        if title:
            block.append(f"Title: {title}")
        if content:
            block.append(f"Content: {content}")
        if when is not None:
            block.append(f"When: {when}")
        entries.append(block)
    if not entries:
        return "No notifications."
    lines = [f"Notifications ({len(entries)}):"]
    for block in entries:
        lines.append("")
        for line in block:
            lines.extend(_wrap_line(line))
    return "\n".join(lines)


def _render_network(data: Any) -> str:
    info = _as_dict(data)
    if not info or all(value is None for value in info.values()):
        return "No network info."
    operator = info.get("network_operator_name")
    network_type = info.get("network_type")
    roaming = _yes_no(info.get("network_roaming"))
    data_enabled = _yes_no(info.get("data_enabled"))
    sim_state = info.get("sim_state")
    return "\n".join(
        (
            f"Operator: {_value_text(operator)}",
            f"Network type: {_value_text(network_type)}",
            f"Roaming: {roaming}",
            f"Data enabled: {data_enabled}",
            f"SIM state: {_value_text(sim_state)}",
        )
    )


def render_response(response: Response) -> str:
    """Render a Response to the exact text shown to the user."""
    if not response.ok:
        err = response.error or {}
        message = str(err.get("message", ""))
        hint = err.get("hint")
        if hint:
            return f"{message}\n{hint}"
        return message

    intent = response.intent
    data = response.data

    if intent == "messenger.menu":
        return ""

    if intent in (
        "session.followup",
        "session.confirm",
        "session.cancel",
        "session.choice",
    ):
        if isinstance(data, dict):
            return str(data.get("message", ""))
        return str(data) if data is not None else ""

    if intent == "battery.get":
        return _battery_detail(data)

    if intent == "torch.set":
        info = _as_dict(data)
        enabled = bool(info.get("enabled", False))
        return f"Torch turned {'ON' if enabled else 'OFF'}."

    if intent == "clipboard.get":
        if isinstance(data, dict):
            text = data.get("text", "")
        else:
            text = data if data is not None else ""
        return f"Clipboard: {text}"

    if intent == "clipboard.set":
        return "Clipboard set."

    if intent == "volume.get":
        if isinstance(data, dict):
            entries = data.get("streams", [])
        else:
            entries = data
        if not isinstance(entries, (list, tuple)):
            return str(entries)
        lines = []
        for entry in entries:
            if not isinstance(entry, dict):
                lines.append(str(entry))
                continue
            stream = str(entry.get("stream", "?")).lower()
            vol = entry.get("volume", 0)
            max_vol = entry.get("max_volume", 15)
            lines.append(f"{stream}: {vol}/{max_vol}")
        return "\n".join(lines)

    if intent == "volume.set":
        info = _as_dict(data)
        stream = info.get("stream", "")
        level = info.get("level", 0)
        return f"Volume {stream} set to {level}."

    if intent == "brightness.set":
        info = _as_dict(data)
        return f"Brightness set to {info.get('level', 0)}."

    if intent == "vibrate":
        info = _as_dict(data)
        return f"Device vibrated for {info.get('seconds', 1)}s."

    if intent == "toast.show":
        return "Toast shown."

    if intent == "notification.show":
        return "Notification shown."

    if intent == "notifications.list":
        return _render_notifications_list(data)

    if intent == "speech.say":
        return "Spoken."

    if intent == "speech.listen":
        if isinstance(data, dict):
            text = data.get("text", "")
        else:
            text = data if data is not None else ""
        return f"Heard: {text}"

    if intent == "wifi.get":
        if isinstance(data, str):
            return data
        info = _as_dict(data)
        ssid = info.get("ssid", "unknown")
        rssi = info.get("rssi", "unknown")
        freq = info.get("frequency_mhz", "unknown")
        return f"Wi-Fi: {ssid}  signal {rssi} dBm  {freq} MHz"

    if intent == "wifi.set":
        info = _as_dict(data)
        enabled = bool(info.get("enabled", False))
        return f"Wi-Fi turned {'ON' if enabled else 'OFF'}."

    if intent == "wake.set":
        info = _as_dict(data)
        enabled = bool(info.get("enabled", False))
        return f"Wake lock {'enabled' if enabled else 'disabled'}."

    if intent == "fingerprint.auth":
        return "Fingerprint verified."

    if intent == "file.scan":
        info = _as_dict(data)
        output = str(info.get("output", "")).strip()
        if output:
            return output
        path = info.get("path")
        return f"Scanned: {path}" if path else "Scan complete."

    if intent == "file.pick":
        info = _as_dict(data)
        path = info.get("path", data if isinstance(data, str) else "")
        return f"File picked: {path}"

    if intent == "camera.info":
        return _render_cameras(data)

    if intent == "audio.info":
        return _render_audio(data)

    if intent == "wifi.scan":
        return _render_wifi_scan(data)

    if intent == "sensor.list":
        return _render_sensors(data)

    if intent == "sensor.light":
        return _render_sensor_light(data)

    if intent == "sensor.compass":
        return _render_sensor_compass(data)

    if intent == "sensor.accelerometer":
        return _render_sensor_accelerometer(data)

    if intent == "sensor.magnetometer":
        return _render_sensor_magnetometer(data)

    if intent == "network.status":
        return _render_network(data)

    if intent == "location.get":
        if isinstance(data, str):
            return data
        info = _as_dict(data)
        lat = info.get("latitude", "?")
        lon = info.get("longitude", "?")
        alt = info.get("altitude", "?")
        acc = info.get("accuracy", "?")
        return (
            f"Latitude: {lat}\n"
            f"Longitude: {lon}\n"
            f"Altitude: {alt} m\n"
            f"Accuracy: ±{acc} m"
        )

    if intent == "photo.take":
        info = _as_dict(data)
        path = info.get("path", data if isinstance(data, str) else "")
        return f"Photo saved: {path}"

    if intent == "record.start":
        if isinstance(data, str):
            return data
        info = _as_dict(data)
        return f"Recording started: {info.get('path', '')}"

    if intent == "record.stop":
        if isinstance(data, str):
            return data
        info = _as_dict(data)
        path = info.get("path")
        if path is None:
            return "Recording stopped."
        return f"Recording saved: {path}"

    if intent == "media.play":
        info = _as_dict(data)
        output = info.get("output")
        if output and not str(output).startswith("Error"):
            return f"Playback: {str(output).strip()}"
        return "Playback ready."

    if intent in ("media.pause", "media.resume", "media.stop"):
        if isinstance(data, dict):
            output = data.get("output", "")
        else:
            output = data if data is not None else ""
        return f"Media: {str(output).strip()}"

    if intent == "file.share":
        return "File shared."

    if intent == "file.open":
        return "File opened."

    if intent == "contacts.list":
        return _render_contacts_list(data)

    if intent == "contacts.find":
        return _render_contacts_find(data)

    if intent == "phone.call":
        info = _as_dict(data)
        name = str(info.get("name", "")).strip()
        return f"Calling {name}..." if name else "Calling..."

    if intent == "sms.request":
        info = _as_dict(data)
        name = str(info.get("name", "")).strip()
        return format_sms_sent(name)

    if intent == "whatsapp.request":
        return WHATSAPP_UNAVAILABLE

    if intent == "dialog.ask":
        if isinstance(data, dict):
            if data.get("cancelled"):
                response_text = "Cancelled"
            else:
                response_text = data.get("text", "")
                if not response_text:
                    response_text = "(empty)"
        else:
            response_text = data if data is not None else "Cancelled"
            if response_text == "":
                response_text = "(empty)"
        return f"Dialog: {response_text}"

    return str(data) if data is not None else ""


__all__ = [
    "CANCELLED_MESSAGE",
    "FOLLOWUP_MESSAGES",
    "FUZZY_CONFIRMATION_TEMPLATE",
    "MODEL_CONFIRMATION_TEMPLATE",
    "SMS_MESSAGE_PROMPT",
    "WHATSAPP_UNAVAILABLE",
    "describe_model_action",
    "followup_prompt",
    "format_cancelled",
    "format_fuzzy_confirmation",
    "format_model_confirmation",
    "format_sms_sent",
    "format_parse_error",
    "format_platform_error",
    "build_parse_error",
    "build_platform_error",
    "build_error",
    "build_invalid_request_error",
    "build_unexpected_error",
    "build_volume_max_error",
    "render_response",
]
