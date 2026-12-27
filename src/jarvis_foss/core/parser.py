"""Strict backend command parser producing validated Request envelopes.

Pure stdlib, no Termux or UI imports. App commands (/help, /clear, /exit) are
handled by the TUI and never reach this module.
"""

from __future__ import annotations

from typing import Any

from jarvis_foss.core.envelope import Request
from jarvis_foss.core.nlu.fuzzy import correct_typos
from jarvis_foss.core.nlu.lexicon import (
    GENERAL_ARTICLES,
    PICK_LEADING_GRAMMAR,
    PICK_OBJECTS,
    SCAN_NATURAL_LEADING,
    SCAN_OBJECTS,
    WIFI_SCAN_PATH_WORDS,
)
from jarvis_foss.core.nlu.normalize import analyze
from jarvis_foss.core.nlu.match import parse_smart, parse_smart_payload

SUPPORTED_COMMANDS = (
    "battery",
    "torch",
    "clip",
    "volume",
    "brightness",
    "vibrate",
    "toast",
    "notify",
    "say",
    "wifi",
    "camera",
    "audio",
    "sensors",
    "network",
    "location",
    "photo",
    "record",
    "play",
    "media",
    "listen",
    "share",
    "open",
    "dialog",
    "wake",
    "fingerprint",
    "scan",
    "pick",
)

#: Commands whose trailing <text> keeps the user's original capitalisation.
TEXT_COMMANDS = ("clip", "toast", "notify", "say")

#: Commands that take a file path argument (preserving capitalisation).
FILE_COMMANDS = ("share", "open", "scan")

#: Valid audio streams for the volume command (from termux-volume -h).
VOLUME_STREAMS = ("alarm", "music", "notification", "ring", "system", "call")

#: Stream aliases (e.g. "media" → "music").
VOLUME_STREAM_ALIASES = {"media": "music"}


class ParseError(ValueError):
    """Raised when user input cannot be parsed as a valid backend command."""

    def __init__(
        self,
        code: str,
        context: dict[str, Any] | None = None,
    ) -> None:
        self.code = code
        self.context = context or {}
        super().__init__(self._fallback_message())

    def _fallback_message(self) -> str:
        return f"Parse error: {self.code}"

    def __str__(self) -> str:
        from jarvis_foss.core.responder import format_parse_error

        return format_parse_error(self)


def _request(
    intent: str,
    args: dict[str, Any],
    rule: str,
    text: str,
) -> Request:
    return Request(
        intent=intent,
        args=args,
        source={"text": text, "rule": rule, "match": "exact"},
    )


def _smart_request(
    intent: str,
    args: dict[str, Any],
    rule: str,
    text: str,
) -> Request:
    return Request(
        intent=intent,
        args=args,
        source={"text": text, "rule": rule, "match": "smart"},
    )


def _looks_like_wifi_scan_path(path: str) -> bool:
    tokens = analyze(path).tokens
    if not tokens:
        return False
    allowed = set(WIFI_SCAN_PATH_WORDS)
    has_wifi = any(
        token in ("wifi", "wi-fi", "wireless", "network", "networks")
        for token in tokens
    )
    return has_wifi and all(token in allowed for token in tokens)


def _looks_like_fingerprint_scan(value: str) -> bool:
    tokens = analyze(value).tokens
    if any(
        token in ("fingerprint", "fingerprints", "biometric", "biometrics")
        for token in tokens
    ):
        return True
    return any(
        tokens[index] == "finger"
        and tokens[index + 1] in ("print", "prints")
        for index in range(len(tokens) - 1)
    )


def _looks_like_natural_scan(args: tuple[str, ...]) -> bool:
    lowered = [arg.lower() for arg in args]
    if not lowered:
        return False
    if lowered[0] in SCAN_NATURAL_LEADING:
        return True
    if (
        lowered[0] in GENERAL_ARTICLES
        and len(lowered) > 1
        and lowered[1] in SCAN_OBJECTS
    ):
        return True
    return False


def _looks_like_natural_pick(args: tuple[str, ...]) -> bool:
    lowered = [arg.lower() for arg in args]
    if not lowered:
        return False
    first = lowered[0]
    if first in PICK_LEADING_GRAMMAR or first in PICK_OBJECTS:
        return True
    if (
        first in ("my", "your", "this", "that", "our")
        and len(lowered) > 1
        and lowered[1] in PICK_OBJECTS
    ):
        return True
    return False


def _strip_outer_quote_pair(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    return value


def _validate_pick_name(name: str) -> None:
    if "/" in name or ".." in name:
        raise ParseError(
            "invalid_argument",
            {"kind": "pick_invalid_name", "name": name},
        )


def _resolve_brightness_value(descriptor: dict[str, Any]) -> int:
    kind = descriptor.get("type")
    if kind == "number":
        return int(descriptor["value"])
    if kind == "percent":
        percent = int(descriptor["value"])
        if not (0 <= percent <= 100):
            raise ParseError("percent_range", {"kind": "percent_range", "value": percent})
        return (percent * 255 + 50) // 100
    if kind == "half":
        return 128
    if kind == "max":
        return 255
    if kind == "mute":
        return 0
    raise ParseError("invalid_argument", {"kind": "brightness_usage"})


def _build_smart_request(smart: dict[str, Any], text: str) -> Request | None:
    intent = smart["intent"]
    args = smart.get("args") or {}
    rule = smart.get("rule") or "smart"

    if intent == "torch.set":
        return _smart_request(
            intent, {"enabled": bool(args["enabled"])}, rule, text
        )

    if intent in ("battery.get", "volume.get"):
        return _smart_request(intent, {}, rule, text)

    if intent in ("wake.set", "wifi.set"):
        return _smart_request(
            intent, {"enabled": bool(args["enabled"])}, rule, text
        )

    if intent == "brightness.set":
        level = _resolve_brightness_value(args["value"])
        if not (0 <= level <= 255):
            raise ParseError("brightness_range", {"kind": "brightness_range", "level": level})
        return _smart_request(intent, {"level": level}, rule, text)

    if intent == "vibrate":
        descriptor = args["value"]
        seconds = int(descriptor.get("value", 0))
        if not (1 <= seconds <= 10):
            raise ParseError("vibrate_range", {"kind": "vibrate_range", "seconds": seconds})
        return _smart_request(intent, {"seconds": seconds}, rule, text)

    if intent in (
        "wifi.get",
        "wifi.scan",
        "camera.info",
        "audio.info",
        "sensor.list",
        "network.status",
        "location.get",
        "record.start",
        "record.stop",
        "media.pause",
        "media.resume",
        "media.stop",
        "speech.listen",
        "clipboard.get",
        "fingerprint.auth",
    ):
        return _smart_request(intent, {}, rule, text)

    if intent in (
        "toast.show",
        "notification.show",
        "speech.say",
        "clipboard.set",
    ):
        return _smart_request(intent, {"text": args["text"]}, rule, text)

    if intent in ("file.share", "file.open", "media.play"):
        return _smart_request(intent, {"path": args["path"]}, rule, text)

    if intent == "file.scan":
        path = str(args["path"])
        # "scan wifi" and "scan my fingerprint" must remain their own commands.
        if _looks_like_wifi_scan_path(path) or _looks_like_fingerprint_scan(path):
            return None
        return _smart_request(intent, {"path": path}, rule, text)

    if intent == "file.pick":
        name = args.get("name")
        if name is not None:
            name = str(name)
            _validate_pick_name(name)
            if not name.strip():
                name = None
        pick_args: dict[str, Any] = {}
        if name is not None:
            pick_args["name"] = name
        return _smart_request(intent, pick_args, rule, text)

    if intent == "dialog.ask":
        return _smart_request(
            intent, {"question": args["question"]}, rule, text
        )

    if intent == "photo.take":
        camera = args.get("camera", "back")
        if camera not in ("front", "back"):
            raise ParseError("photo_usage", {"kind": "photo_usage"})
        return _smart_request(intent, {"camera": camera}, rule, text)

    if intent == "volume.set":
        stream = args.get("stream", "music")
        descriptor = args["value"]
        kind = descriptor.get("type")
        if kind == "number":
            level = int(descriptor["value"])
            if level < 0:
                raise ParseError("volume_negative", {"kind": "volume_negative", "level": level})
            return _smart_request(
                intent, {"stream": stream, "level": level}, rule, text
            )
        if kind == "mute":
            return _smart_request(
                intent, {"stream": stream, "level": 0}, rule, text
            )
        if kind == "percent":
            percent = int(descriptor["value"])
            if not (0 <= percent <= 100):
                raise ParseError("percent_range", {"kind": "percent_range", "value": percent})
            relative_rule = f"volume.set.relative:percent:{percent}"
            return _smart_request(
                intent,
                {"stream": stream, "level": 0},
                relative_rule,
                text,
            )
        if kind == "half":
            return _smart_request(
                intent,
                {"stream": stream, "level": 0},
                "volume.set.relative:half",
                text,
            )
        if kind == "max":
            return _smart_request(
                intent,
                {"stream": stream, "level": 0},
                "volume.set.relative:max",
                text,
            )

    return None


def _is_location_share(tokens: list[str]) -> bool:
    return bool(tokens) and tokens[0] in ("share", "send") and "location" in tokens


def parse_command(raw: str) -> Request:
    """Parse raw command text into a validated Request envelope."""
    text = raw.strip()
    if not text:
        raise ParseError("missing_argument", {"kind": "empty"})
    return _parse_command(text, text, allow_fuzzy=True)


def _parse_command(
    text: str,
    original_text: str,
    *,
    allow_fuzzy: bool,
) -> Request:
    aligned = analyze(text)
    tokens = list(aligned.tokens)
    if _is_location_share(tokens):
        raise ParseError("noop", {"kind": "noop"})

    # FLOW: exact parser first, unchanged.
    try:
        exact = _exact_parse(text)
    except ParseError as original_error:
        # Bare "camera" / "audio" are usage errors; they need their info
        # subcommand rather than matching the smart noun-only pattern.
        if (
            original_error.context.get("kind")
            in ("camera_usage", "audio_usage")
            and tokens in (["camera"], ["audio"])
        ):
            raise original_error
        # Only if it raises ParseError, try the smart parser.
        if original_error.context.get("kind") != "play_reserved":
            smart_payload = parse_smart_payload(aligned, text)
            if smart_payload:
                intent = smart_payload["intent"]
                if intent == "noop":
                    raise ParseError("noop", {"kind": "noop"})
                request = _build_smart_request(smart_payload, text)
                if request is not None:
                    return request

        smart = parse_smart(tokens)
        if smart:
            intent = smart["intent"]
            if intent == "noop" or intent.startswith("query_"):
                raise ParseError(intent, {"kind": intent})
            request = _build_smart_request(smart, text)
            if request is not None:
                return request

        # If that doesn't match, try a single-edit typo correction.
        if allow_fuzzy:
            correction = correct_typos(text, aligned)
            if (
                correction is not None
                and correction.corrected_text != text
            ):
                try:
                    corrected = _parse_command(
                        correction.corrected_text,
                        original_text,
                        allow_fuzzy=False,
                    )
                except ParseError as corrected_error:
                    kind = corrected_error.context.get("kind")
                    if (
                        corrected_error.code == "noop"
                        or kind == "noop"
                        or corrected_error.code.startswith("query_")
                    ):
                        raise corrected_error
                    raise original_error
                corrected.source = {
                    "text": original_text,
                    "rule": corrected.source["rule"],
                    "match": "fuzzy",
                }
                return corrected

        # If that doesn't match, raise the ORIGINAL error.
        raise original_error

    # "notify me <text>" uses the smart notification grammar, not exact
    # notify text that would otherwise include the word "me".
    if tokens[:2] == ["notify", "me"]:
        smart_payload = parse_smart_payload(aligned, text)
        if smart_payload and smart_payload["intent"] != "noop":
            request = _build_smart_request(smart_payload, text)
            if request is not None:
                return request
        raise ParseError(
            "missing_argument", {"kind": "usage_text", "command": "notify"}
        )
    return exact


def _exact_parse(text: str) -> Request:
    parts = text.split()
    name = parts[0].lower()
    args = tuple(parts[1:])

    if name not in SUPPORTED_COMMANDS:
        raise ParseError(
            "unknown_request",
            {"kind": "unknown_command", "command": parts[0]},
        )

    # --- clip ---
    if name == "clip":
        if len(args) == 0:
            raise ParseError("missing_argument", {"kind": "clip_usage"})
        sub = args[0].lower()
        if sub == "get":
            if len(args) != 1:
                raise ParseError("invalid_argument", {"kind": "clip_get_usage"})
            return _request("clipboard.get", {}, "clip.get", text)
        if sub == "set":
            if len(args) < 2:
                raise ParseError("missing_argument", {"kind": "clip_set_usage"})
            # Preserve the user's original capitalisation in <text>.
            clip_text = " ".join(parts[2:])
            return _request(
                "clipboard.set", {"text": clip_text}, "clip.set", text
            )
        raise ParseError("invalid_argument", {"kind": "clip_usage"})

    # --- volume ---
    if name == "volume":
        if len(args) == 0:
            return _request("volume.get", {}, "volume.get", text)
        if len(args) == 1:
            # volume <level> → defaults to music stream
            try:
                level = int(args[0])
            except ValueError:
                raise ParseError(
                    "invalid_argument",
                    {"kind": "invalid_volume_level", "value": args[0]},
                )
            if level < 0:
                raise ParseError(
                    "invalid_argument",
                    {"kind": "volume_negative", "level": level},
                )
            return _request(
                "volume.set",
                {"stream": "music", "level": level},
                "volume.set",
                text,
            )
        if len(args) != 2:
            raise ParseError("invalid_argument", {"kind": "volume_usage"})
        stream = args[0].lower()
        stream = VOLUME_STREAM_ALIASES.get(stream, stream)
        if stream not in VOLUME_STREAMS:
            raise ParseError(
                "invalid_argument",
                {"kind": "invalid_stream", "stream": args[0]},
            )
        try:
            level = int(args[1])
        except ValueError:
            raise ParseError(
                "invalid_argument",
                {"kind": "invalid_volume_level", "value": args[1]},
            )
        if level < 0:
            raise ParseError(
                "invalid_argument",
                {"kind": "volume_negative", "level": level},
            )
        return _request(
            "volume.set",
            {"stream": stream, "level": level},
            "volume.set",
            text,
        )

    # --- brightness ---
    if name == "brightness":
        if len(args) != 1:
            code = "missing_argument" if len(args) == 0 else "invalid_argument"
            raise ParseError(code, {"kind": "brightness_usage"})
        try:
            level = int(args[0])
        except ValueError:
            raise ParseError(
                "invalid_argument",
                {"kind": "invalid_brightness", "value": args[0]},
            )
        if not (0 <= level <= 255):
            raise ParseError(
                "invalid_argument",
                {"kind": "brightness_range", "level": level},
            )
        return _request(
            "brightness.set", {"level": level}, "brightness.set", text
        )

    # --- no-argument commands ---
    if name == "wifi":
        if args and args[0].lower() == "scan":
            if len(args) != 1:
                raise ParseError(
                    "invalid_argument",
                    {"kind": "wifi_scan_usage"},
                )
            return _request("wifi.scan", {}, "wifi.scan", text)
        if len(args) == 1 and args[0].lower() in ("on", "off"):
            enabled = args[0].lower() == "on"
            return _request(
                "wifi.set", {"enabled": enabled}, "wifi.set", text
            )
        if len(args) != 0:
            raise ParseError(
                "invalid_argument",
                {"kind": "usage_command", "command": "wifi"},
            )
        return _request("wifi.get", {}, "wifi.get", text)

    if name == "location":
        if len(args) != 0:
            raise ParseError(
                "invalid_argument",
                {"kind": "usage_command", "command": "location"},
            )
        return _request("location.get", {}, "location.get", text)

    if name in ("camera", "audio"):
        if len(args) != 1 or args[0].lower() != "info":
            code = "missing_argument" if len(args) == 0 else "invalid_argument"
            raise ParseError(code, {"kind": f"{name}_usage"})
        intent = f"{name}.info"
        return _request(intent, {}, intent, text)

    if name == "sensors":
        if len(args) != 0:
            raise ParseError(
                "invalid_argument",
                {"kind": "sensor_usage"},
            )
        return _request("sensor.list", {}, "sensor.list", text)

    if name == "network":
        if len(args) != 0:
            raise ParseError(
                "invalid_argument",
                {"kind": "network_usage"},
            )
        return _request("network.status", {}, "network.status", text)

    # --- vibrate [seconds] ---
    if name == "vibrate":
        if len(args) == 0:
            return _request("vibrate", {"seconds": 1}, "vibrate", text)
        if len(args) != 1:
            raise ParseError("invalid_argument", {"kind": "vibrate_usage"})
        try:
            seconds = int(args[0])
        except ValueError:
            raise ParseError(
                "invalid_argument",
                {"kind": "invalid_vibrate", "value": args[0]},
            )
        if not (1 <= seconds <= 10):
            raise ParseError(
                "invalid_argument",
                {"kind": "vibrate_range", "seconds": seconds},
            )
        return _request("vibrate", {"seconds": seconds}, "vibrate", text)

    # --- text commands (capitalisation preserved) ---
    if name in TEXT_COMMANDS:
        if len(args) < 1:
            raise ParseError(
                "missing_argument",
                {"kind": "usage_text", "command": name},
            )
        text_value = " ".join(args)
        intent_map = {
            "toast": "toast.show",
            "notify": "notification.show",
            "say": "speech.say",
        }
        intent = intent_map.get(name)
        if intent is not None:
            return _request(intent, {"text": text_value}, name, text)
        # clip is handled above; this branch is unreachable.
        raise ParseError("unknown_request", {"kind": "unknown_command", "command": name})

    # --- battery ---
    if name == "battery":
        if len(args) != 0:
            raise ParseError("invalid_argument", {"kind": "battery_usage"})
        return _request("battery.get", {}, "battery.get", text)

    # --- torch ---
    if name == "torch":
        if len(args) != 1 or args[0].lower() not in ("on", "off"):
            code = "missing_argument" if len(args) == 0 else "invalid_argument"
            raise ParseError(code, {"kind": "torch_usage"})
        enabled = args[0].lower() == "on"
        return _request("torch.set", {"enabled": enabled}, "torch.set", text)

    # --- wake ---
    if name == "wake":
        if len(args) != 1 or args[0].lower() not in ("on", "off"):
            code = "missing_argument" if len(args) == 0 else "invalid_argument"
            raise ParseError(code, {"kind": "wake_usage"})
        enabled = args[0].lower() == "on"
        return _request("wake.set", {"enabled": enabled}, "wake.set", text)

    # --- fingerprint ---
    if name == "fingerprint":
        if len(args) != 0:
            raise ParseError(
                "invalid_argument", {"kind": "fingerprint_usage"}
            )
        return _request("fingerprint.auth", {}, "fingerprint.auth", text)

    # --- scan <file> ---
    if name == "scan":
        if len(args) == 0:
            raise ParseError("missing_argument", {"kind": "scan_usage"})
        full_path = " ".join(args)
        # Leave natural scan wording, Wi-Fi scans and fingerprint scans to the
        # smart parser.
        if (
            _looks_like_wifi_scan_path(full_path)
            or _looks_like_fingerprint_scan(full_path)
            or _looks_like_natural_scan(args)
        ):
            raise ParseError("missing_argument", {"kind": "scan_usage"})
        return _request("file.scan", {"path": full_path}, "file.scan", text)

    # --- pick [name] ---
    if name == "pick":
        if len(args) == 0:
            return _request("file.pick", {}, "file.pick", text)
        if _looks_like_natural_pick(args):
            raise ParseError("missing_argument", {"kind": "pick_usage"})
        full_name = _strip_outer_quote_pair(" ".join(args))
        if not full_name.strip():
            raise ParseError("missing_argument", {"kind": "pick_usage"})
        _validate_pick_name(full_name)
        return _request("file.pick", {"name": full_name}, "file.pick", text)

    # --- photo ---
    if name == "photo":
        if len(args) != 1 or args[0].lower() not in ("front", "back"):
            code = "missing_argument" if len(args) == 0 else "invalid_argument"
            raise ParseError(code, {"kind": "photo_usage"})
        camera = args[0].lower()
        return _request("photo.take", {"camera": camera}, "photo.take", text)

    # --- record ---
    if name == "record":
        if len(args) != 1 or args[0].lower() not in ("start", "stop"):
            code = "missing_argument" if len(args) == 0 else "invalid_argument"
            raise ParseError(code, {"kind": "record_usage"})
        action = args[0].lower()
        intent = "record.start" if action == "start" else "record.stop"
        return _request(intent, {}, intent, text)

    # --- play <file> ---
    if name == "play":
        if len(args) == 0:
            raise ParseError("missing_argument", {"kind": "play_usage"})
        # Keep the entire remaining text as the file path (preserves spaces)
        full_path = " ".join(args)
        # Reject file args that match media command subwords to avoid ambiguity
        if full_path.lower().split()[0] in ("pause", "resume", "stop"):
            raise ParseError("invalid_argument", {"kind": "play_reserved"})
        return _request("media.play", {"path": full_path}, "media.play", text)

    # --- media pause/resume/stop ---
    if name == "media":
        if len(args) == 0:
            raise ParseError("missing_argument", {"kind": "media_usage"})
        sub = args[0].lower()
        if sub in ("pause", "resume", "stop"):
            if len(args) != 1:
                raise ParseError(
                    "invalid_argument",
                    {"kind": "media_extra", "sub": sub},
                )
            return _request(f"media.{sub}", {}, f"media.{sub}", text)
        raise ParseError("invalid_argument", {"kind": "media_usage"})

    # --- listen ---
    if name == "listen":
        if len(args) != 0:
            raise ParseError("invalid_argument", {"kind": "listen_usage"})
        return _request("speech.listen", {}, "speech.listen", text)

    # --- share ---
    if name == "share":
        if len(args) == 0:
            raise ParseError("missing_argument", {"kind": "share_usage"})
        # Keep the entire remaining text as the file path (preserves spaces)
        full_path = " ".join(args)
        return _request("file.share", {"path": full_path}, "file.share", text)

    # --- open ---
    if name == "open":
        if len(args) == 0:
            raise ParseError("missing_argument", {"kind": "open_usage"})
        # Keep the entire remaining text as the file path (preserves spaces)
        full_path = " ".join(args)
        return _request("file.open", {"path": full_path}, "file.open", text)

    # --- dialog ---
    if name == "dialog":
        if len(args) < 1:
            raise ParseError("missing_argument", {"kind": "dialog_usage"})
        # Preserve the user's original capitalisation and join all words
        question = " ".join(args)
        return _request(
            "dialog.ask", {"question": question}, "dialog.ask", text
        )

    raise ParseError(
        "unknown_request",
        {"kind": "unknown_command", "command": parts[0]},
    )


parse_request = parse_command

__all__ = [
    "ParseError",
    "SUPPORTED_COMMANDS",
    "TEXT_COMMANDS",
    "FILE_COMMANDS",
    "VOLUME_STREAMS",
    "VOLUME_STREAM_ALIASES",
    "parse_command",
    "parse_request",
]
