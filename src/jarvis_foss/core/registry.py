"""Single registry of supported Jarvis-FOSS intents and their arguments.

Pure standard library; no Termux or UI imports.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ArgSpec:
    """Argument definition for an intent."""

    name: str
    type: str  # "string" | "integer" | "boolean" | "enum"
    required: bool = True
    choices: tuple[str, ...] = ()
    minimum: int | None = None
    maximum: int | None = None
    default: Any = None


@dataclass(frozen=True)
class IntentSpec:
    """Description of one supported intent."""

    name: str
    args: tuple[ArgSpec, ...] = ()
    needs_confirmation: bool = False
    help_text: str = ""

    @property
    def argument_names(self) -> tuple[str, ...]:
        return tuple(arg.name for arg in self.args)

    @property
    def argument_types(self) -> dict[str, str]:
        return {arg.name: arg.type for arg in self.args}

    @property
    def ranges(self) -> dict[str, tuple[int | None, int | None]]:
        return {
            arg.name: (arg.minimum, arg.maximum)
            for arg in self.args
            if arg.minimum is not None or arg.maximum is not None
        }

    @property
    def help(self) -> str:
        return self.help_text


class RegistryError(ValueError):
    """Raised when arguments do not match the intent registry."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


VOLUME_STREAMS = ("alarm", "music", "notification", "ring", "system", "call")


REGISTRY: dict[str, IntentSpec] = {
    "battery.get": IntentSpec(
        name="battery.get",
        help_text="Show battery status.",
    ),
    "torch.set": IntentSpec(
        name="torch.set",
        args=(
            ArgSpec(
                name="enabled",
                type="boolean",
                required=True,
            ),
        ),
        help_text="Turn the flashlight on or off (torch on | torch off).",
    ),
    "clipboard.get": IntentSpec(
        name="clipboard.get",
        help_text="Show the clipboard text (clip get).",
    ),
    "clipboard.set": IntentSpec(
        name="clipboard.set",
        args=(
            ArgSpec(name="text", type="string", required=True),
        ),
        help_text="Set the clipboard text (clip set <text>).",
    ),
    "volume.get": IntentSpec(
        name="volume.get",
        help_text="Show audio stream volumes.",
    ),
    "volume.set": IntentSpec(
        name="volume.set",
        args=(
            ArgSpec(
                name="stream",
                type="enum",
                required=True,
                choices=VOLUME_STREAMS,
            ),
            ArgSpec(
                name="level",
                type="integer",
                required=True,
                minimum=0,
            ),
        ),
        help_text="Set a stream volume (volume [stream] <level>).",
    ),
    "brightness.set": IntentSpec(
        name="brightness.set",
        args=(
            ArgSpec(
                name="level",
                type="integer",
                required=True,
                minimum=0,
                maximum=255,
            ),
        ),
        help_text="Set screen brightness (brightness <0-255>).",
    ),
    "vibrate": IntentSpec(
        name="vibrate",
        args=(
            ArgSpec(
                name="seconds",
                type="integer",
                required=False,
                minimum=1,
                maximum=10,
                default=1,
            ),
        ),
        help_text="Vibrate for 1-10 seconds (vibrate [seconds]).",
    ),
    "toast.show": IntentSpec(
        name="toast.show",
        args=(
            ArgSpec(name="text", type="string", required=True),
        ),
        help_text="Show a toast message (toast <text>).",
    ),
    "notification.show": IntentSpec(
        name="notification.show",
        args=(
            ArgSpec(name="text", type="string", required=True),
        ),
        help_text="Show a notification (notify <text>).",
    ),
    "notifications.list": IntentSpec(
        name="notifications.list",
        help_text="List the phone's notifications (notifications).",
    ),
    "speech.say": IntentSpec(
        name="speech.say",
        args=(
            ArgSpec(name="text", type="string", required=True),
        ),
        help_text="Speak text aloud (say <text>).",
    ),
    "speech.listen": IntentSpec(
        name="speech.listen",
        help_text="Convert speech to text (listen).",
    ),
    "wifi.get": IntentSpec(
        name="wifi.get",
        help_text="Show Wi-Fi connection info.",
    ),
    "wifi.scan": IntentSpec(
        name="wifi.scan",
        help_text="Scan nearby Wi-Fi networks (wifi scan).",
    ),
    "camera.info": IntentSpec(
        name="camera.info",
        help_text="Show camera info (camera info).",
    ),
    "audio.info": IntentSpec(
        name="audio.info",
        help_text="Show audio info (audio info).",
    ),
    "sensor.list": IntentSpec(
        name="sensor.list",
        help_text="List device sensors (sensors).",
    ),
    "sensor.light": IntentSpec(
        name="sensor.light",
        help_text="Read ambient light level (light level).",
    ),
    "sensor.compass": IntentSpec(
        name="sensor.compass",
        help_text="Read compass heading (compass).",
    ),
    "sensor.accelerometer": IntentSpec(
        name="sensor.accelerometer",
        help_text="Read accelerometer axes (accelerometer).",
    ),
    "sensor.magnetometer": IntentSpec(
        name="sensor.magnetometer",
        help_text="Read magnetic field (magnetometer).",
    ),
    "network.status": IntentSpec(
        name="network.status",
        help_text="Show mobile network status (network).",
    ),
    "location.get": IntentSpec(
        name="location.get",
        help_text="Get device location.",
    ),
    "photo.take": IntentSpec(
        name="photo.take",
        args=(
            ArgSpec(
                name="camera",
                type="enum",
                required=True,
                choices=("front", "back"),
            ),
        ),
        help_text="Take a photo with the front or back camera.",
    ),
    "record.start": IntentSpec(
        name="record.start",
        help_text="Start recording audio (record start).",
    ),
    "record.stop": IntentSpec(
        name="record.stop",
        help_text="Stop recording audio (record stop).",
    ),
    "media.play": IntentSpec(
        name="media.play",
        args=(
            ArgSpec(name="path", type="string", required=True),
        ),
        help_text="Play a media file (play <file>).",
    ),
    "media.pause": IntentSpec(
        name="media.pause",
        help_text="Pause media playback (media pause).",
    ),
    "media.resume": IntentSpec(
        name="media.resume",
        help_text="Resume media playback (media resume).",
    ),
    "media.stop": IntentSpec(
        name="media.stop",
        help_text="Stop media playback (media stop).",
    ),
    "file.share": IntentSpec(
        name="file.share",
        args=(
            ArgSpec(name="path", type="string", required=True),
        ),
        help_text="Share a file (share <file>).",
    ),
    "file.open": IntentSpec(
        name="file.open",
        args=(
            ArgSpec(name="path", type="string", required=True),
        ),
        help_text="Open a file (open <file>).",
    ),
    "dialog.ask": IntentSpec(
        name="dialog.ask",
        args=(
            ArgSpec(name="question", type="string", required=True),
        ),
        help_text="Ask a question in a dialog (dialog <question>).",
    ),
    "wake.set": IntentSpec(
        name="wake.set",
        args=(
            ArgSpec(name="enabled", type="boolean", required=True),
        ),
        help_text="Enable or disable the wake lock (wake on | wake off).",
    ),
    "wifi.set": IntentSpec(
        name="wifi.set",
        args=(
            ArgSpec(name="enabled", type="boolean", required=True),
        ),
        help_text="Turn Wi-Fi on or off (wifi on | wifi off).",
    ),
    "fingerprint.auth": IntentSpec(
        name="fingerprint.auth",
        help_text="Verify your fingerprint (fingerprint).",
    ),
    "file.scan": IntentSpec(
        name="file.scan",
        args=(
            ArgSpec(name="path", type="string", required=True),
        ),
        help_text="Scan a file (scan <file>).",
    ),
    "file.pick": IntentSpec(
        name="file.pick",
        args=(
            ArgSpec(name="name", type="string", required=False),
        ),
        help_text="Pick a file into ~/jarvis-media (pick [name]).",
    ),
    "contacts.list": IntentSpec(
        name="contacts.list",
        help_text="List contact names (contacts).",
    ),
    "contacts.find": IntentSpec(
        name="contacts.find",
        args=(
            ArgSpec(name="name", type="string", required=True),
        ),
        help_text="Find a contact's number (contacts <name>).",
    ),
    "call.request": IntentSpec(
        name="call.request",
        args=(
            ArgSpec(name="target", type="string", required=True),
        ),
        needs_confirmation=True,
        help_text="Call a contact or number (call <name|number>).",
    ),
    "sms.request": IntentSpec(
        name="sms.request",
        args=(
            ArgSpec(name="target", type="string", required=True),
        ),
        needs_confirmation=True,
        help_text="Send an SMS to a contact or number.",
    ),
    "message.request": IntentSpec(
        name="message.request",
        args=(
            ArgSpec(name="target", type="string", required=True),
        ),
        needs_confirmation=True,
        help_text="Send a message, choosing the messenger.",
    ),
    "whatsapp.request": IntentSpec(
        name="whatsapp.request",
        args=(
            ArgSpec(name="target", type="string", required=True),
        ),
        needs_confirmation=True,
        help_text="WhatsApp placeholder (not available yet).",
    ),
}

#: Convenient alias used by callers/tests.
INTENTS = REGISTRY


def get_intent(name: str) -> IntentSpec | None:
    return REGISTRY.get(name)


def validate_arguments(intent: str, args: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalize ``args`` for ``intent``.

    Raises ``RegistryError`` with a standard error code on failure.
    Returns a new dict including defaults for omitted optional arguments.
    """
    spec = REGISTRY.get(intent)
    if spec is None:
        raise RegistryError("unknown_request", f"Unknown intent: {intent}")
    if not isinstance(args, dict):
        raise RegistryError("invalid_argument", "Arguments must be an object")

    known = {arg.name: arg for arg in spec.args}
    for name in args:
        if name not in known:
            raise RegistryError("invalid_argument", f"Unknown argument: {name}")

    normalized: dict[str, Any] = {}
    for arg in spec.args:
        if arg.name not in args:
            if arg.required:
                raise RegistryError(
                    "missing_argument", f"Missing argument: {arg.name}"
                )
            normalized[arg.name] = arg.default
            continue
        value = args[arg.name]
        if (
            value is None
            and intent == "file.pick"
            and arg.name == "name"
        ):
            normalized[arg.name] = None
            continue
        if arg.type == "string":
            if not isinstance(value, str):
                raise RegistryError(
                    "invalid_argument", f"Argument {arg.name} must be a string"
                )
        elif arg.type == "boolean":
            if not isinstance(value, bool):
                raise RegistryError(
                    "invalid_argument", f"Argument {arg.name} must be a boolean"
                )
        elif arg.type == "integer":
            if isinstance(value, bool) or not isinstance(value, int):
                raise RegistryError(
                    "invalid_argument", f"Argument {arg.name} must be an integer"
                )
        elif arg.type == "enum":
            if not isinstance(value, str) or value not in arg.choices:
                raise RegistryError(
                    "invalid_argument", f"Invalid value for {arg.name}"
                )
        else:
            raise RegistryError(
                "invalid_argument", f"Unknown type for {arg.name}"
            )

        if arg.type == "integer":
            if arg.minimum is not None and value < arg.minimum:
                raise RegistryError(
                    "invalid_argument", f"Argument {arg.name} is too small"
                )
            if arg.maximum is not None and value > arg.maximum:
                raise RegistryError(
                    "invalid_argument", f"Argument {arg.name} is too large"
                )
        normalized[arg.name] = value

    return normalized


__all__ = [
    "ArgSpec",
    "IntentSpec",
    "RegistryError",
    "REGISTRY",
    "INTENTS",
    "VOLUME_STREAMS",
    "get_intent",
    "validate_arguments",
]
