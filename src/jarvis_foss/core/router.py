"""Async command router dispatching parsed v0.1 commands to a Platform."""

from jarvis_foss.core.models import CommandResult, ParsedCommand
from jarvis_foss.core.parser import ParseError, parse_command
from jarvis_foss.platforms.base import Platform, PlatformError

HELP_TEXT = (
    "Available commands:\n"
    "  help       Show this help\n"
    "  clear      Clear output log\n"
    "  exit       Quit Jarvis-FOSS\n"
    "  battery    Show battery status\n"
    "  torch on   Turn flashlight on\n"
    "  torch off  Turn flashlight off"
)


class CommandRouter:
    """Routes v0.1 commands to built-in actions or the active Platform."""

    def __init__(self, platform: Platform) -> None:
        self._platform = platform

    async def execute(self, raw: str) -> CommandResult:
        """Parse and execute a raw command string without raising on user/platform errors."""
        try:
            command = parse_command(raw)
        except ParseError as exc:
            return CommandResult(ok=False, message=str(exc))

        return await self.dispatch(command)

    async def dispatch(self, command: ParsedCommand) -> CommandResult:
        """Dispatch an already-parsed command."""
        if command.name == "help":
            return CommandResult(ok=True, message=HELP_TEXT)

        if command.name == "clear":
            return CommandResult(ok=True, action="clear")

        if command.name == "exit":
            return CommandResult(ok=True, message="Goodbye.", action="exit")

        if command.name == "battery":
            try:
                info = await self._platform.get_battery()
            except PlatformError as exc:
                return CommandResult(ok=False, message=str(exc))
            return CommandResult(ok=True, message=info.format_detail(), battery=info)

        if command.name == "torch":
            enabled = command.args[0] == "on"
            try:
                await self._platform.set_torch(enabled)
            except PlatformError as exc:
                return CommandResult(ok=False, message=str(exc))
            state = "ON" if enabled else "OFF"
            return CommandResult(ok=True, message=f"Torch turned {state}.")

        return CommandResult(
            ok=False,
            message=f"Unknown command: '{command.name}'. Type 'help' to see available commands.",
        )
