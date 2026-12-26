"""Strict v0.1 command parser (pure stdlib, no Termux or UI imports)."""

from jarvis_foss.core.models import ParsedCommand

SUPPORTED_COMMANDS = ("help", "clear", "exit", "battery", "torch")


class ParseError(ValueError):
    """Raised when user input cannot be parsed as a valid v0.1 command."""


def parse_command(raw: str) -> ParsedCommand:
    """Parse raw command text into a ParsedCommand.

    Supported v0.1 commands:
      - help
      - clear
      - exit
      - battery
      - torch on | torch off
    """
    text = raw.strip()
    if not text:
        raise ParseError("Empty command. Type 'help' to see available commands.")

    parts = text.split()
    name = parts[0].lower()
    args = tuple(part.lower() for part in parts[1:])

    if name in ("help", "clear", "exit", "battery"):
        if args:
            raise ParseError(f"Usage: {name}")
        return ParsedCommand(name=name, args=(), raw=text)

    if name == "torch":
        if len(args) != 1 or args[0] not in ("on", "off"):
            raise ParseError("Usage: torch on | torch off")
        return ParsedCommand(name="torch", args=args, raw=text)

    raise ParseError(
        f"Unknown command: '{parts[0]}'. Type 'help' to see available commands."
    )
