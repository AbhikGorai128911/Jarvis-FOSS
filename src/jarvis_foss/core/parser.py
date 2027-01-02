"""Strict backend command parser producing validated Request envelopes.

Pure stdlib, no Termux or UI imports. App commands (/help, /clear, /exit) are
handled by the TUI and never reach this module.
"""

from __future__ import annotations

import re
from typing import Any

from jarvis_foss.core.contacts import (
    PhoneNumberError,
    looks_like_phone_number,
    normalize_phone_number,
)
from jarvis_foss.core.envelope import Request
from jarvis_foss.core.nlu.fuzzy import correct_typos
from jarvis_foss.core.nlu.lexicon import (
    GENERAL_ARTICLES,
    PICK_LEADING_GRAMMAR,
    PICK_OBJECTS,
    QUERY_WORDS,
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
    "notification",
    "notifications",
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
    "contacts",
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


def _looks_like_pick_back_up(args: tuple[str, ...]) -> bool:
    lowered = [arg.lower() for arg in args]
    return len(lowered) >= 3 and lowered[:3] == ["back", "up", "with"]


def _parse_file_picker_request(tokens: list[str]) -> bool:
    """Return True for natural "open the file picker ..." requests."""
    if not tokens or tokens[0] not in ("open", "show", "launch", "bring"):
        return False
    for index in range(1, len(tokens) - 1):
        if tokens[index] == "file" and tokens[index + 1] in (
            "picker",
            "chooser",
        ):
            return True
    return "picker" in tokens and any(
        token in tokens for token in ("select", "choose", "pick")
    )


def _is_calendar_reminder_request(tokens: list[str]) -> bool:
    """Reminder/calendar phrasing is not a file-scan command."""
    calendar_words = {
        "calendar",
        "calendars",
        "calender",
        "calenders",
        "appointment",
        "appointments",
    }
    reminder_words = {"reminder", "reminders", "remind"}
    if any(token in reminder_words for token in tokens):
        return True
    if any(token in calendar_words for token in tokens) and any(
        token in ("add", "create", "set", "make", "schedule", "new")
        for token in tokens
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
        "sensor.light",
        "sensor.compass",
        "sensor.accelerometer",
        "sensor.magnetometer",
        "network.status",
        "location.get",
        "notifications.list",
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


_CONTACT_LOCATOR_SUFFIXES = (
    ("in", "my", "contact", "list"),
    ("in", "the", "contact", "list"),
    ("in", "my", "phone", "contacts"),
    ("in", "my", "contacts"),
    ("in", "the", "contacts"),
    ("in", "contacts"),
    ("in", "contact", "list"),
    ("in", "my", "contact"),
    ("from", "my", "contacts"),
    ("from", "contacts"),
    ("from", "my", "phone"),
    ("on", "my", "phone"),
    ("on", "my", "contacts"),
)

_CONTACT_LIST_WORDS = frozenset(
    {
        "show",
        "list",
        "check",
        "view",
        "display",
        "get",
        "read",
        "see",
        "give",
        "tell",
        "open",
        "find",
        "search",
        "look",
        "up",
        "lookup",
        "count",
        "my",
        "our",
        "your",
        "the",
        "all",
        "me",
        "us",
        "some",
        "any",
        "saved",
        "stored",
        "contacts",
        "contact",
        "list",
        "book",
        "directory",
        "name",
        "names",
        "what",
        "are",
        "who",
        "is",
        "do",
        "i",
        "have",
        "how",
        "many",
        "which",
        "phone",
        "anyone",
        "total",
        "there",
        "know",
        "you",
        "we",
        "of",
        "from",
        "access",
        "browse",
    }
)

_CONTACT_PREFIXES = (
    ("do", "you", "know"),
    ("what", "is", "the"),
    ("what", "are", "the"),
    ("what", "is"),
    ("what", "are"),
    ("tell", "me"),
    ("tell", "us"),
    ("give", "me"),
    ("give", "us"),
    ("show", "me"),
    ("show", "us"),
    ("search", "for"),
    ("look", "up"),
    ("can", "i", "get"),
    ("can", "i", "have"),
    ("could", "i", "get"),
    ("could", "i", "have"),
    ("may", "i", "have"),
    ("get", "me"),
    ("get", "us"),
    ("read", "me"),
    ("read", "us"),
    ("find", "me"),
    ("find", "us"),
    ("i", "want"),
    ("you", "know"),
    ("tell",),
    ("give",),
    ("show",),
    ("get",),
    ("find",),
    ("check",),
    ("search",),
    ("lookup",),
    ("list",),
    ("read",),
    ("see",),
    ("open",),
)

_CONTACT_NUMBER_PRECEDERS = frozenset(
    {"phone", "mobile", "cell", "telephone", "contact"}
)
_CONTACT_NUMBER_FILLERS = frozenset(
    {
        "what",
        "is",
        "the",
        "my",
        "your",
        "our",
        "tell",
        "me",
        "us",
        "give",
        "show",
        "get",
        "find",
        "check",
        "search",
        "look",
        "up",
        "lookup",
        "do",
        "you",
        "know",
        "a",
        "this",
        "that",
        "phone",
        "contact",
        "contacts",
        "list",
        "read",
        "see",
        "open",
        "i",
        "want",
        "need",
    }
)

_CONTACT_FIND_VERBS = frozenset(
    {
        "find",
        "search",
        "lookup",
        "look",
        "show",
        "get",
        "check",
        "see",
        "tell",
        "list",
        "give",
    }
)
_CONTACT_FIND_FILLERS = frozenset(
    {
        "me",
        "us",
        "for",
        "in",
        "inside",
        "my",
        "the",
        "a",
        "an",
        "contact",
        "contacts",
        "named",
        "called",
    }
)


def _posix_raw(aligned: Any, text: str, start: int, end: int) -> str:
    """Return the original raw text spanned by token indices [start, end)."""
    if start >= end:
        return ""
    first_raw = aligned.token_raw[start]
    last_raw = aligned.token_raw[end - 1]
    raw_start = aligned.raw_spans[first_raw][0]
    raw_end = aligned.raw_spans[last_raw][1]
    return text[raw_start:raw_end]


def _clean_contact_name(raw: str, *, strip_possessive: bool) -> str:
    value = _strip_outer_quote_pair(raw.strip()).strip()
    if strip_possessive:
        value = re.sub(r"['’](?:[sS])?$", "", value).rstrip()
    return value


def _contact_has_possessive(token: str) -> bool:
    return token.endswith("'s") or token.endswith("’s") or token.endswith("'") or token.endswith("’")


_CALL_VERBS = frozenset({"call", "phone", "ring"})
_CALL_FORBIDDEN_CHARS = ("*", "#", ",")

_SMS_FORBIDDEN_CHARS = ("*", "#", ",")
_SMS_MESSAGE_STARTERS = frozenset(
    {
        "i",
        "im",
        "you",
        "we",
        "they",
        "please",
        "will",
        "would",
        "can",
        "could",
        "should",
        "am",
        "is",
        "are",
        "was",
        "were",
        "do",
        "does",
        "did",
        "not",
        "never",
        "don",
        "call",
        "tell",
        "come",
        "running",
        "hi",
        "hello",
        "hey",
        "ok",
        "okay",
        "thanks",
        "thank",
        "sorry",
        "bye",
        "goodnight",
        "goodmorning",
        "love",
        "miss",
        "see",
    }
)
_SMS_DOMAIN_TOKENS = frozenset(
    {
        "sms",
        "text",
        "texts",
        "texted",
        "texting",
        "message",
        "messages",
        "messaged",
        "messaging",
        "msg",
        "whatsapp",
        "whatsapps",
    }
)
_SMS_QUESTION_STARTERS = frozenset(QUERY_WORDS) | frozenset(
    {
        "what",
        "who",
        "when",
        "where",
        "why",
        "how",
        "should",
        "can",
        "could",
        "would",
        "will",
    }
)
_SMS_CONNECTOR_PREFIX_RE = re.compile(
    r"^(?:that|saying)(?![\w'’])(?:[\s,:\-]+|$)", re.IGNORECASE
)
_SMS_LONE_I_RE = re.compile(r"(?<![\w'’])i(?![\w'’])")
_SMS_PHONE_CHARS = frozenset("0123456789+-.()")
_MESSAGE_ONLY_WORDS = frozenset({"message", "messages", "msg"})
_MESSAGE_LEAD_VERBS = frozenset({"message", "messages", "msg"})
_SEND_TRANSPORT_WORDS = ("sms", "text", "message", "messages", "whatsapp")
_MESSAGE_COMMAND_ARTICLES = frozenset({"a", "an", "the", "some"})


def format_sms_message(raw: str) -> str:
    """Normalize an SMS draft: drop leading that/saying, capitalize.

    Everything else (case, spaces, emoji, punctuation) is preserved exactly.
    """
    message = str(raw).strip()
    while True:
        updated = _SMS_CONNECTOR_PREFIX_RE.sub(
            "", message, count=1
        ).lstrip()
        if updated == message:
            break
        message = updated
    if not message:
        return ""
    message = _SMS_LONE_I_RE.sub("I", message)
    chars = list(message)
    for index, char in enumerate(chars):
        if char.isalpha():
            chars[index] = char.upper()
            break
    return "".join(chars)


def _leading_negation(tokens: list[str]) -> tuple[int, bool]:
    index = 0
    negated = False
    phrases = (("do", "not"), ("never",), ("not",))
    while index < len(tokens):
        for phrase in phrases:
            if tuple(tokens[index : index + len(phrase)]) == phrase:
                index += len(phrase)
                negated = True
                break
        else:
            break
    return index, negated


def _sms_header_end(tokens: list[str]) -> int | None:
    """Return the token index where an SMS target starts, or None."""
    if not tokens:
        return None
    if tokens[0] in ("sms", "text"):
        index = 1
        if index < len(tokens) and tokens[index] == "to":
            index += 1
        return index
    if tokens[0] == "send":
        index = 1
        if index < len(tokens) and tokens[index] in ("a", "an", "the"):
            index += 1
        if index >= len(tokens) or tokens[index] not in ("sms", "text"):
            return None
        index += 1
        if index < len(tokens) and tokens[index] in (
            "message",
            "messages",
        ):
            index += 1
        if index < len(tokens) and tokens[index] == "to":
            index += 1
        return index
    if tokens[0] == "open":
        index = 1
        if index < len(tokens) and tokens[index] in ("a", "an", "the"):
            index += 1
        if index >= len(tokens) or tokens[index] not in ("sms", "text"):
            return None
        index += 1
        if index < len(tokens) and tokens[index] in (
            "message",
            "messages",
        ):
            index += 1
        elif index < len(tokens) and tokens[index] != "to":
            return None
        if index < len(tokens) and tokens[index] == "to":
            index += 1
        return index
    return None


def _whatsapp_header_end(tokens: list[str]) -> int | None:
    """Return the token index where a WhatsApp target starts, or None."""
    if not tokens:
        return None
    if tokens[0] == "whatsapp":
        index = 1
        if index < len(tokens) and tokens[index] == "to":
            index += 1
        return index
    if tokens[0] == "send":
        index = 1
        if index < len(tokens) and tokens[index] in ("a", "an", "the"):
            index += 1
        if index >= len(tokens) or tokens[index] != "whatsapp":
            return None
        index += 1
        if index < len(tokens) and tokens[index] in (
            "message",
            "messages",
        ):
            index += 1
        if index < len(tokens) and tokens[index] == "to":
            index += 1
        return index
    return None


def _one_edit_apart(first: str, second: str) -> bool:
    """Return True for a single insert/delete/substitute/transposition."""
    if first == second:
        return False
    if abs(len(first) - len(second)) > 1:
        return False
    if len(first) == len(second):
        diff = [i for i in range(len(first)) if first[i] != second[i]]
        if len(diff) == 1:
            return True
        return (
            len(diff) == 2
            and diff[1] == diff[0] + 1
            and first[diff[0]] == second[diff[1]]
            and first[diff[1]] == second[diff[0]]
        )
    short, long = (first, second) if len(first) < len(second) else (second, first)
    index = 0
    skipped = False
    for char in long:
        if index < len(short) and short[index] == char:
            index += 1
        elif skipped:
            return False
        else:
            skipped = True
    return index == len(short)


def _generic_message_shape(tokens: list[str]) -> tuple[str, int] | None:
    """Return how a generic message phrase is shaped.

    ``("simple", index)`` means the target starts at ``index``.
    ``("send_target_message", index)`` means ``index`` is the article in
    "send <target> a message ...".
    """
    if not tokens:
        return None
    if tokens[0] in _MESSAGE_LEAD_VERBS:
        index = 1
        if index < len(tokens) and tokens[index] == "to":
            index += 1
        return ("simple", index)
    if tokens[0] == "tell":
        if len(tokens) <= 1 or tokens[1] == "me":
            return None
        return ("simple", 1)
    if tokens[0] != "send":
        return None
    index = 1
    if index < len(tokens) and tokens[index] in ("a", "an", "the"):
        index += 1
    if index < len(tokens) and tokens[index] in _MESSAGE_ONLY_WORDS:
        index += 1
        if index < len(tokens) and tokens[index] == "to":
            index += 1
        return ("simple", index)
    # Also catch "send Mom a message ..." while leaving notification/toast
    # phrases such as "send a notification saying a message" alone.
    for position in range(1, len(tokens) - 1):
        if (
            tokens[position] in _MESSAGE_COMMAND_ARTICLES
            and tokens[position + 1] in _MESSAGE_ONLY_WORDS
        ):
            before = tokens[1:position]
            if not before:
                continue
            if any(
                token in ("notification", "notifications", "toast")
                for token in before
            ):
                continue
            return ("send_target_message", position)
    return None


def _message_command_request(tokens: list[str]) -> bool:
    """Return True for generic message/message-menu phrasings."""
    return _generic_message_shape(tokens) is not None


def _send_transport_typo(tokens: list[str]) -> bool:
    """Return True for 'send a <typo of sms/text/message> ...' phrases."""
    if not tokens or tokens[0] != "send":
        return False
    index = 1
    if index < len(tokens) and tokens[index] in ("a", "an", "the"):
        index += 1
    if index >= len(tokens):
        return False
    token = tokens[index]
    if token in _SEND_TRANSPORT_WORDS or len(token) < 3:
        return False
    return any(
        _one_edit_apart(token, word) for word in _SEND_TRANSPORT_WORDS
    )


def _raw_token_is_phoneish(raw: str) -> bool:
    value = re.sub(r"[?!,;:]+$", "", raw.strip())
    if not value or not any(char.isdigit() for char in value):
        return False
    return all(char in _SMS_PHONE_CHARS for char in value)


def _parse_sms_request(text: str, aligned: Any) -> Request | None:
    """Match explicit SMS, WhatsApp, and generic message phrases."""
    tokens = list(aligned.tokens)
    if not tokens:
        return None

    neg_end, negated = _leading_negation(tokens)
    if negated:
        rest = tokens[neg_end:]
        if (
            _sms_header_end(rest) is not None
            or _whatsapp_header_end(rest) is not None
            or _generic_message_shape(rest) is not None
        ):
            raise ParseError("noop", {"kind": "noop"})
        return None

    sms_header = _sms_header_end(tokens)
    whatsapp_header = _whatsapp_header_end(tokens)
    generic_shape = _generic_message_shape(tokens)
    if (
        sms_header is None
        and whatsapp_header is None
        and generic_shape is None
    ):
        if tokens[0] in _SMS_QUESTION_STARTERS and (
            any(token in _SMS_DOMAIN_TOKENS for token in tokens)
            or ("tell" in tokens and "me" not in tokens)
        ):
            raise ParseError("query_sms", {"kind": "query_sms"})
        if _send_transport_typo(tokens):
            raise ParseError(
                "unknown_request",
                {"kind": "unknown_command", "command": tokens[0]},
            )
        return None

    if sms_header is not None:
        mode = "sms"
        intent = "sms.request"
        source_text = "sms"
        usage_kind = "sms_usage"
    elif whatsapp_header is not None:
        mode = "whatsapp"
        intent = "whatsapp.request"
        source_text = "whatsapp"
        usage_kind = "whatsapp_usage"
    else:
        assert generic_shape is not None
        mode = "message"
        intent = "message.request"
        source_text = "message"
        usage_kind = "message_usage"

    def span(index: int) -> tuple[int, int]:
        raw_index = aligned.token_raw[index]
        return aligned.raw_spans[raw_index]

    if mode == "message" and generic_shape[0] == "send_target_message":
        article_pos = generic_shape[1]
        target_index = 1
        if target_index < len(tokens) and tokens[target_index] == "to":
            target_index += 1
        target_last = article_pos - 1
        if target_last < target_index:
            raise ParseError("missing_argument", {"kind": usage_kind})
        target_start = span(target_index)[0]
        target_end = span(target_last)[1]
        target_raw = text[target_start:target_end]
        message_index = article_pos + 2
        if message_index < len(tokens):
            message_raw = text[span(message_index)[0]:]
        else:
            message_raw = ""
    else:
        header = (
            sms_header
            if mode == "sms"
            else whatsapp_header
            if mode == "whatsapp"
            else generic_shape[1]
        )
        assert header is not None
        if header >= len(tokens):
            raise ParseError("missing_argument", {"kind": usage_kind})

        connector_index: int | None = None
        for index in range(header + 1, len(tokens)):
            if tokens[index] not in ("that", "saying"):
                continue
            preceding = tokens[header:index]
            if any(token in _SMS_MESSAGE_STARTERS for token in preceding):
                continue
            connector_index = index
            break

        if connector_index is not None:
            target_start = span(header)[0]
            target_end = span(connector_index)[0]
            message_start = span(connector_index)[1]
            target_raw = text[target_start:target_end]
            message_raw = text[message_start:]
        else:
            target_start = span(header)[0]
            end_index = header
            first_raw = text[span(header)[0] : span(header)[1]]
            if _raw_token_is_phoneish(first_raw):
                while end_index + 1 < len(tokens):
                    next_raw = text[
                        span(end_index + 1)[0] : span(end_index + 1)[1]
                    ]
                    if not _raw_token_is_phoneish(next_raw):
                        break
                    end_index += 1
            else:
                # A multi-word contact name followed directly by a message
                # ("sms Fake Mom i will be late") ends where the message starts.
                for index in range(header + 1, len(tokens)):
                    token = tokens[index]
                    if token in _SMS_MESSAGE_STARTERS or token.startswith(
                        ("i'", "i’")
                    ):
                        end_index = index - 1
                        break
            target_end = span(end_index)[1]
            target_raw = text[target_start:target_end]
            message_raw = text[target_end:]

    target = _strip_outer_quote_pair(target_raw.strip()).strip()
    target = re.sub(r"[?!.,;:]+$", "", target).strip()
    if not target:
        raise ParseError("missing_argument", {"kind": usage_kind})
    if any(char in target for char in _SMS_FORBIDDEN_CHARS):
        raise ParseError(
            "invalid_argument", {"kind": "invalid_phone_number"}
        )
    if looks_like_phone_number(target):
        try:
            normalize_phone_number(target)
        except PhoneNumberError:
            raise ParseError(
                "invalid_argument", {"kind": "invalid_phone_number"}
            )

    if text.rstrip().endswith("?") and not message_raw.strip():
        raise ParseError("query_sms", {"kind": "query_sms"})
    message = format_sms_message(message_raw)
    # Keep the draft message and raw phrase out of the serialized envelope.
    request = _request(intent, {"target": target}, intent, source_text)
    if message:
        # The draft rides outside the serialized envelope so /debug and
        # request logs never contain the message text.
        request._sms_message = message  # type: ignore[attr-defined]
    return request


def _parse_call_request(text: str, aligned: Any) -> Request | None:
    """Match ``call/phone/ring <name or number>`` phrases only."""
    tokens = list(aligned.tokens)
    if not tokens or tokens[0] not in _CALL_VERBS:
        return None
    if len(tokens) == 1:
        raise ParseError("missing_argument", {"kind": "call_usage"})

    verb_raw = aligned.token_raw[0]
    last_raw = aligned.token_raw[-1]
    start = aligned.raw_spans[verb_raw][1]
    end = aligned.raw_spans[last_raw][1]
    target = _strip_outer_quote_pair(text[start:end].strip()).strip()
    target = re.sub(r"[?!.]+$", "", target).strip()
    if not target:
        raise ParseError("missing_argument", {"kind": "call_usage"})
    if any(char in target for char in _CALL_FORBIDDEN_CHARS):
        raise ParseError(
            "invalid_argument", {"kind": "invalid_phone_number"}
        )
    if looks_like_phone_number(target):
        try:
            normalize_phone_number(target)
        except PhoneNumberError:
            raise ParseError(
                "invalid_argument", {"kind": "invalid_phone_number"}
            )
    return _request("call.request", {"target": target}, "call.request", text)


def _parse_contacts_natural(text: str, aligned: Any) -> Request | None:
    """Match natural contacts phrases while preserving the typed name."""
    tokens = list(aligned.tokens)
    if not tokens:
        return None

    # Strip a trailing "in my contacts"/"from contacts" locator.
    has_locator = False
    for suffix in _CONTACT_LOCATOR_SUFFIXES:
        if len(tokens) >= len(suffix) and tuple(tokens[-len(suffix):]) == suffix:
            tokens = tokens[: -len(suffix)]
            has_locator = True
            break
    if not tokens:
        return None

    # --- contacts.list natural phrasings ---
    if has_locator and tokens and all(
        token in _CONTACT_LIST_WORDS for token in tokens
    ):
        return _smart_request(
            "contacts.list", {}, "contacts.list.smart", text
        )
    if (
        ("contacts" in tokens
         or ("contact" in tokens and len(tokens) > 1))
        and all(token in _CONTACT_LIST_WORDS for token in tokens)
    ):
        return _smart_request(
            "contacts.list", {}, "contacts.list.smart", text
        )

    def extract(start: int, end: int, *, possessive: bool = True) -> str | None:
        raw = _posix_raw(aligned, text, start, end)
        name = _clean_contact_name(raw, strip_possessive=possessive)
        return name or None

    # --- "what is X's number" / "X's phone number" ---
    suffix_start: int | None = None
    if tokens[-1] == "number":
        suffix_start = len(tokens) - 1
        if (
            len(tokens) >= 2
            and tokens[-2] in _CONTACT_NUMBER_PRECEDERS
        ):
            suffix_start -= 1
    elif tokens[-1] in ("phone", "mobile", "cell", "telephone"):
        suffix_start = len(tokens) - 1

    if suffix_start is not None and suffix_start > 0:
        prefix_end = 0
        changed = True
        while changed:
            changed = False
            for prefix in _CONTACT_PREFIXES:
                if (
                    tuple(tokens[prefix_end : prefix_end + len(prefix)])
                    == prefix
                ):
                    prefix_end += len(prefix)
                    changed = True
                    break
        name_start = prefix_end
        if name_start < suffix_start and _contact_has_possessive(
            tokens[suffix_start - 1]
        ):
            name = extract(name_start, suffix_start, possessive=True)
            if name:
                return _smart_request(
                    "contacts.find",
                    {"name": name},
                    "contacts.find.smart.number",
                    text,
                )

    # --- "what is the number for X" / "phone number of X" ---
    for connector_index, token in enumerate(tokens):
        if token not in ("for", "of"):
            continue
        if connector_index == 0 or connector_index + 1 >= len(tokens):
            continue
        before = connector_index - 1
        number_start: int | None = None
        if tokens[before] == "number":
            number_start = before
            if (
                number_start > 0
                and tokens[number_start - 1] in _CONTACT_NUMBER_PRECEDERS
            ):
                number_start -= 1
        elif tokens[before] in ("phone", "mobile", "cell", "telephone"):
            number_start = before
        if number_start is None:
            continue
        prefix_tokens = tokens[:number_start]
        if not all(word in _CONTACT_NUMBER_FILLERS for word in prefix_tokens):
            continue
        name = extract(connector_index + 1, len(tokens), possessive=True)
        if name:
            return _smart_request(
                "contacts.find",
                {"name": name},
                "contacts.find.smart.for",
                text,
            )

    # --- "find X in my contacts" / "search contacts for X" ---
    index = 0
    verb_found = False
    if len(tokens) >= 2 and tokens[:2] == ["look", "up"] and (
        has_locator or "contact" in tokens or "contacts" in tokens
    ):
        index = 2
        verb_found = True
    elif (
        tokens[0] in _CONTACT_FIND_VERBS
        and (has_locator or "contact" in tokens or "contacts" in tokens)
    ):
        index = 1
        verb_found = True
    if verb_found:
        while index < len(tokens) and tokens[index] in _CONTACT_FIND_FILLERS:
            index += 1
        if index < len(tokens):
            name = extract(index, len(tokens), possessive=True)
            if name:
                return _smart_request(
                    "contacts.find",
                    {"name": name},
                    "contacts.find.smart.find",
                    text,
                )

    return None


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
    sms_request = _parse_sms_request(text, aligned)
    if sms_request is not None:
        return sms_request
    if _is_location_share(tokens):
        raise ParseError("noop", {"kind": "noop"})
    if _parse_file_picker_request(tokens):
        return _smart_request("file.pick", {}, "file.pick", text)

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
        if _is_calendar_reminder_request(tokens):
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

        contacts_request = _parse_contacts_natural(text, aligned)
        if contacts_request is not None:
            return contacts_request

        call_request = _parse_call_request(text, aligned)
        if call_request is not None:
            return call_request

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
                # Never fuzzy-match into a phone call or SMS.
                if corrected.intent in (
                    "call.request",
                    "sms.request",
                    "message.request",
                    "whatsapp.request",
                ):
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

    # --- notifications ---
    if name == "notifications":
        if len(args) != 0:
            raise ParseError(
                "invalid_argument",
                {"kind": "notifications_usage"},
            )
        return _request("notifications.list", {}, "notifications.list", text)

    # --- notification (singular): list with no text, create with text ---
    if name == "notification":
        if len(args) == 0:
            return _request("notifications.list", {}, "notification.list", text)
        text_value = " ".join(args)
        return _request(
            "notification.show", {"text": text_value}, "notification", text
        )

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

    # --- contacts [name] ---
    if name == "contacts":
        if len(args) == 0:
            return _request("contacts.list", {}, "contacts.list", text)
        query = text.split(None, 1)[1].strip()
        query = _strip_outer_quote_pair(query)
        if not query.strip():
            raise ParseError("missing_argument", {"kind": "contacts_usage"})
        return _request(
            "contacts.find", {"name": query}, "contacts.find", text
        )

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
        if _looks_like_natural_pick(args) or _looks_like_pick_back_up(args):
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
    "format_sms_message",
    "parse_command",
    "parse_request",
]
