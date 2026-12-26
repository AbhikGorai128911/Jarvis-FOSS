"""Strict v0.1 backend command parser (pure stdlib, no Termux or UI imports).

Only backend commands live here. App commands (/help, /clear, /exit) are
handled by the TUI itself and never reach this module.
"""

from jarvis_foss.core.models import ParsedCommand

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
    "location",
    "photo",
    "record",
    "play",
    "media",
    "listen",
    "share",
    "open",
    "dialog",
)

#: Commands whose trailing <text> keeps the user's original capitalisation.
TEXT_COMMANDS = ("clip", "toast", "notify", "say")

#: Commands that take a file path argument (preserving capitalisation).
FILE_COMMANDS = ("share", "open")

#: Valid audio streams for the volume command (from termux-volume -h).
VOLUME_STREAMS = ("alarm", "music", "notification", "ring", "system", "call")

#: Stream aliases (e.g. "media" → "music").
VOLUME_STREAM_ALIASES = {"media": "music"}


class ParseError(ValueError):
    """Raised when user input cannot be parsed as a valid v0.1 backend command."""


def parse_command(raw: str) -> ParsedCommand:
    """Parse raw command text into a ParsedCommand.

    Supported v0.1 backend commands:
      - battery
      - torch on | torch off
      - clip get | clip set <text>
      - volume | volume <stream> <level>
      - brightness <0-255>
      - vibrate
      - toast <text>
      - notify <text>
      - say <text>
      - wifi
      - location

    help, clear and exit are no longer backend commands. Typed without a
    leading ``/`` they are unknown commands.
    """
    text = raw.strip()
    if not text:
        raise ParseError("Empty command. Type /help to see available commands.")

    parts = text.split()
    name = parts[0].lower()
    args = tuple(parts[1:])

    if name not in SUPPORTED_COMMANDS:
        raise ParseError(
            f"Unknown command: '{parts[0]}'. Type /help to see available commands."
        )

    # --- clip ---
    if name == "clip":
        if len(args) == 0:
            raise ParseError("Usage: clip get | clip set <text>")
        sub = args[0].lower()
        if sub == "get":
            if len(args) != 1:
                raise ParseError("Usage: clip get")
            return ParsedCommand(name="clip", args=("get",), raw=text)
        if sub == "set":
            if len(args) < 2:
                raise ParseError("Usage: clip set <text>")
            # Preserve the user's original capitalisation in <text>.
            clip_text = " ".join(parts[2:])
            return ParsedCommand(name="clip", args=("set", clip_text), raw=text)
        raise ParseError("Usage: clip get | clip set <text>")

    # --- volume ---
    if name == "volume":
        if len(args) == 0:
            return ParsedCommand(name="volume", args=(), raw=text)
        if len(args) == 1:
            # volume <level> → defaults to music stream
            try:
                level = int(args[0])
            except ValueError:
                raise ParseError(f"Invalid volume level '{args[0]}'. Must be an integer.")
            if level < 0:
                raise ParseError(f"Volume level {level} must be >= 0.")
            return ParsedCommand(name="volume", args=("music", str(level)), raw=text)
        if len(args) != 2:
            raise ParseError("Usage: volume <stream> <level>")
        stream = args[0].lower()
        stream = VOLUME_STREAM_ALIASES.get(stream, stream)
        if stream not in VOLUME_STREAMS:
            raise ParseError(
                f"Invalid stream '{args[0]}'. Valid streams: "
                + ", ".join(VOLUME_STREAMS)
            )
        try:
            level = int(args[1])
        except ValueError:
            raise ParseError(f"Invalid volume level '{args[1]}'. Must be an integer.")
        if level < 0:
            raise ParseError(f"Volume level {level} must be >= 0.")
        return ParsedCommand(name="volume", args=(stream, str(level)), raw=text)

    # --- brightness ---
    if name == "brightness":
        if len(args) != 1:
            raise ParseError("Usage: brightness <0-255>")
        try:
            level = int(args[0])
        except ValueError:
            raise ParseError(f"Invalid brightness '{args[0]}'. Must be 0-255.")
        if not (0 <= level <= 255):
            raise ParseError(f"Brightness {level} must be between 0 and 255.")
        return ParsedCommand(name="brightness", args=(str(level),), raw=text)

    # --- no-argument commands ---
    if name in ("wifi", "location"):
        if len(args) != 0:
            raise ParseError(f"Usage: {name}")
        return ParsedCommand(name=name, args=(), raw=text)

    # --- vibrate [seconds] ---
    if name == "vibrate":
        if len(args) == 0:
            return ParsedCommand(name="vibrate", args=(), raw=text)
        if len(args) != 1:
            raise ParseError("Usage: vibrate [seconds]")
        try:
            seconds = int(args[0])
        except ValueError:
            raise ParseError(f"Invalid vibrate duration '{args[0]}'. Must be 1-10 seconds.")
        if not (1 <= seconds <= 10):
            raise ParseError(f"Vibrate duration {seconds} must be between 1 and 10 seconds.")
        return ParsedCommand(name="vibrate", args=(str(seconds),), raw=text)

    # --- text commands (capitalisation preserved) ---
    if name in TEXT_COMMANDS:
        if len(args) < 1:
            raise ParseError(f"Usage: {name} <text>")
        text_value = " ".join(args)
        return ParsedCommand(name=name, args=(text_value,), raw=text)

    # --- battery ---
    if name == "battery":
        if len(args) != 0:
            raise ParseError("Usage: battery")
        return ParsedCommand(name="battery", args=(), raw=text)

    # --- torch ---
    if name == "torch":
        if len(args) != 1 or args[0].lower() not in ("on", "off"):
            raise ParseError("Usage: torch on | torch off")
        return ParsedCommand(name="torch", args=(args[0].lower(),), raw=text)

    # --- photo ---
    if name == "photo":
        if len(args) != 1 or args[0].lower() not in ("front", "back"):
            raise ParseError("Usage: photo front | photo back")
        return ParsedCommand(name="photo", args=(args[0].lower(),), raw=text)

    # --- record ---
    if name == "record":
        if len(args) != 1 or args[0].lower() not in ("start", "stop"):
            raise ParseError("Usage: record start | record stop")
        return ParsedCommand(name="record", args=(args[0].lower(),), raw=text)

    # --- play <file> ---
    if name == "play":
        if len(args) == 0:
            raise ParseError("Usage: play <file>")
        # Keep the entire remaining text as the file path (preserves spaces)
        # args[0] is just the first word; the full path is the joined remaining text
        full_path = " ".join(args)
        # Reject file args that match media command subwords to avoid ambiguity
        if full_path.lower().split()[0] in ("pause", "resume", "stop"):
            raise ParseError("Usage: play <file> | media pause | media resume | media stop")
        return ParsedCommand(name="play", args=(full_path,), raw=text)

    # --- media pause/resume/stop ---
    if name == "media":
        if len(args) == 0:
            raise ParseError("Usage: media pause | media resume | media stop")
        sub = args[0].lower()
        if sub in ("pause", "resume", "stop"):
            if len(args) != 1:
                raise ParseError(f"Usage: media {sub} (no file needed)")
            return ParsedCommand(name="media", args=(sub,), raw=text)
        raise ParseError(f"Usage: media pause | media resume | media stop")

    # --- listen ---
    if name == "listen":
        if len(args) != 0:
            raise ParseError("Usage: listen")
        return ParsedCommand(name="listen", args=(), raw=text)

    # --- share ---
    if name == "share":
        if len(args) == 0:
            raise ParseError("Usage: share <file>")
        # Keep the entire remaining text as the file path (preserves spaces)
        full_path = " ".join(args)
        return ParsedCommand(name="share", args=(full_path,), raw=text)

    # --- open ---
    if name == "open":
        if len(args) == 0:
            raise ParseError("Usage: open <file>")
        # Keep the entire remaining text as the file path (preserves spaces)
        full_path = " ".join(args)
        return ParsedCommand(name="open", args=(full_path,), raw=text)

    # --- dialog ---
    if name == "dialog":
        if len(args) < 1:
            raise ParseError("Usage: dialog <question>")
        # Preserve the user's original capitalisation and join all words
        question = " ".join(args)
        return ParsedCommand(name="dialog", args=(question,), raw=text)

    raise ParseError(
        f"Unknown command: '{parts[0]}'. Type /help to see available commands."
    )
