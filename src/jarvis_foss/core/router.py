"""Async command router dispatching parsed v0.1 backend commands to a Platform.

App commands (/help, /clear, /exit) are handled by the TUI itself and never
reach this router.
"""

from jarvis_foss.core.models import CommandResult, ParsedCommand
from jarvis_foss.core.parser import ParseError, parse_command
from jarvis_foss.platforms.base import Platform, PlatformError


class CommandRouter:
    """Routes v0.1 backend commands to the active Platform."""

    def __init__(self, platform: Platform) -> None:
        self._platform = platform

    async def execute(self, raw: str) -> CommandResult:
        """Parse and execute a raw backend command string without raising on user/platform errors."""
        try:
            command = parse_command(raw)
        except ParseError as exc:
            return CommandResult(ok=False, message=str(exc))

        return await self.dispatch(command)

    async def dispatch(self, command: ParsedCommand) -> CommandResult:
        """Dispatch an already-parsed backend command."""
        name = command.name

        if name == "battery":
            try:
                info = await self._platform.get_battery()
            except PlatformError as exc:
                return CommandResult(ok=False, message=str(exc))
            return CommandResult(ok=True, message=info.format_detail(), battery=info)

        if name == "torch":
            enabled = command.args[0] == "on"
            try:
                await self._platform.set_torch(enabled)
            except PlatformError as exc:
                return CommandResult(ok=False, message=str(exc))
            state = "ON" if enabled else "OFF"
            return CommandResult(ok=True, message=f"Torch turned {state}.")

        if name == "clip":
            sub = command.args[0]
            if sub == "get":
                try:
                    text = await self._platform.get_clipboard()
                except PlatformError as exc:
                    return CommandResult(ok=False, message=str(exc))
                return CommandResult(ok=True, message=f"Clipboard: {text}")
            # sub == "set"
            try:
                await self._platform.set_clipboard(command.args[1])
            except PlatformError as exc:
                return CommandResult(ok=False, message=str(exc))
            return CommandResult(ok=True, message="Clipboard set.")

        if name == "volume":
            if len(command.args) == 0:
                try:
                    info = await self._platform.get_volume()
                except PlatformError as exc:
                    return CommandResult(ok=False, message=str(exc))
                return CommandResult(ok=True, message=info)
            stream, level = command.args
            try:
                await self._platform.set_volume(stream, int(level))
            except PlatformError as exc:
                return CommandResult(ok=False, message=str(exc))
            return CommandResult(ok=True, message=f"Volume {stream} set to {level}.")

        if name == "brightness":
            try:
                await self._platform.set_brightness(int(command.args[0]))
            except PlatformError as exc:
                return CommandResult(ok=False, message=str(exc))
            return CommandResult(ok=True, message=f"Brightness set to {command.args[0]}.")

        if name == "vibrate":
            seconds = int(command.args[0]) if command.args else 1
            try:
                await self._platform.vibrate(seconds)
            except PlatformError as exc:
                return CommandResult(ok=False, message=str(exc))
            return CommandResult(ok=True, message=f"Device vibrated for {seconds}s.")

        if name == "toast":
            try:
                await self._platform.toast(command.args[0])
            except PlatformError as exc:
                return CommandResult(ok=False, message=str(exc))
            return CommandResult(ok=True, message="Toast shown.")

        if name == "notify":
            try:
                await self._platform.notify(command.args[0])
            except PlatformError as exc:
                return CommandResult(ok=False, message=str(exc))
            return CommandResult(ok=True, message="Notification shown.")

        if name == "say":
            try:
                await self._platform.speak(command.args[0])
            except PlatformError as exc:
                return CommandResult(ok=False, message=str(exc))
            return CommandResult(ok=True, message="Spoken.")

        if name == "wifi":
            try:
                info = await self._platform.get_wifi()
            except PlatformError as exc:
                return CommandResult(ok=False, message=str(exc))
            return CommandResult(ok=True, message=info)

        if name == "location":
            try:
                info = await self._platform.get_location()
            except PlatformError as exc:
                return CommandResult(ok=False, message=str(exc))
            return CommandResult(ok=True, message=info)

        return CommandResult(
            ok=False,
            message=f"Unknown command: '{command.name}'. Type /help to see available commands.",
        )
