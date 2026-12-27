"""Textual screens for Jarvis-FOSS."""

import json

from jarvis_foss import __version__
from jarvis_foss.core.router import CommandRouter
from jarvis_foss.platforms.base import Platform
from jarvis_foss.tui.theme import build_logo
from jarvis_foss.tui.widgets import KeyHints, OutputLog

from textual import work
from textual.binding import Binding
from textual.containers import Container, Vertical
from textual.events import Resize
from textual.screen import Screen
from textual.widgets import Input, Static

#: /help text listing both app and backend commands.
#: Every line fits within 40 columns.
HELP_TEXT = (
    "App commands (type /command):\n"
    "  /help   Show this help\n"
    "  /clear  Clear output log\n"
    "  /debug  Toggle debug mode\n"
    "  /exit   Quit Jarvis-FOSS\n"
    "\n"
    "Backend commands (type command):\n"
    "  battery       Show battery\n"
    "  torch on|off  Turn flashlight\n"
    "  clip get      Get clip\n"
    "  clip set <t>  Set clip\n"
    "  volume        Show volumes\n"
    "  volume <l>    Set music volume\n"
    "  volume <stream> <l>  Set stream volume\n"
    "  brightness <0-255>  Set brightness\n"
    "  vibrate [s]   Vibrate 1-10 seconds\n"
    "  photo front|back  Take photo\n"
    "  record start|stop   Record audio\n"
    "  play <file>   Play media file\n"
    "  media pause    Pause playback\n"
    "  media resume   Resume playback\n"
    "  media stop     Stop playback\n"
    "  listen        Speech to text\n"
    "  share <file>  Share a file\n"
    "  open <file>   Open a file\n"
    "  dialog <question>  Ask a question\n"
    "  wifi          Show Wi-Fi info\n"
    "  wifi on|off   Turn Wi-Fi on/off\n"
    "  wifi scan     Scan Wi-Fi networks\n"
    "  wake on|off   Wake lock on/off\n"
    "  fingerprint   Verify fingerprint\n"
    "  scan <file>   Scan a file\n"
    "  pick [name]   Pick a file\n"
    "  camera info   Show cameras\n"
    "  audio info    Show audio info\n"
    "  sensors       List sensors\n"
    "  network       Mobile network status\n"
    "  location      Get device location\n"
    "  contacts      List contact names\n"
    "  contacts <name>  Find contact number\n"
    "\n"
    "Examples of natural phrases:\n"
    "  what's my battery\n"
    "  turn on the torch\n"
    "  set volume to 8"
)


#: Short error for unknown slash commands.
UNKNOWN_SLASH_ERROR = "Unknown slash command. Type /help to see available commands."


class MainScreen(Screen):
    """Main application screen: home hero, output log, input bar, key hints."""

    BINDINGS = [
        Binding("ctrl+c", "quit", "Quit", priority=True),
        Binding("ctrl+q", "quit", "Quit", show=True),
    ]

    def __init__(self, router: CommandRouter, platform: Platform) -> None:
        super().__init__(classes="home")
        self._router = router
        self._platform = platform
        self._is_home = True
        self._debug = False

    def compose(self):
        yield Vertical(
            Static(build_logo(0), id="logo"),
            Static(f"v{__version__}", id="version"),
            id="home-hero",
        )
        yield OutputLog(id="output")
        yield Container(
            Input(placeholder="Type a command... (/help)", id="command-input"),
            id="input-bar",
        )
        yield KeyHints(id="key-hints")

    def on_mount(self) -> None:
        self._refresh_logo(self.size.width or self.app.size.width)
        self.query_one("#command-input", Input).focus()

    def on_resize(self, event: Resize) -> None:
        self._refresh_logo(event.size.width)

    def _refresh_logo(self, width: int) -> None:
        self.query_one("#logo", Static).update(build_logo(width))

    def _show_home(self) -> None:
        self._is_home = True
        self.add_class("home")
        self._refresh_logo(self.size.width or self.app.size.width)

    def _show_output(self) -> None:
        if self._is_home:
            self._is_home = False
            self.remove_class("home")

    def action_clear(self) -> None:
        """Clear output log and bring the home logo back."""
        self._router.clear_session()
        self.query_one("#output", OutputLog).clear()
        self._show_home()

    @work
    async def _handle_command(self, raw: str) -> None:
        """Run a command in a background worker so the UI stays responsive.

        Slash commands (/help, /clear, /debug, /exit) are handled by the TUI
        itself and never reach the parser or router. Everything else goes to
        the backend router.
        """
        output = self.query_one("#output", OutputLog)

        if raw.strip().startswith("/"):
            stripped = raw.strip().lstrip("/").strip()
            name = stripped.split()[0].lower() if stripped else ""

            if name == "clear":
                self._router.clear_session()
                output.clear()
                self._show_home()
                output.write_line("")
                output.scroll_end()
                return

            self._show_output()
            output.write_line(f"> {raw}")
            if name == "help":
                output.write_line(HELP_TEXT)
            elif name == "debug":
                self._debug = not self._debug
                output.write_line(
                    "Debug mode ON." if self._debug else "Debug mode OFF."
                )
            elif name == "exit":
                self.app.exit()
            else:
                output.write_line(UNKNOWN_SLASH_ERROR)
            output.write_line("")
            output.scroll_end()
            return

        result = await self._router.execute_raw(raw)
        if result.action == "clear":
            output.clear()
            self._show_home()
            return

        self._show_output()
        output.write_line(f"> {raw}")
        if self._debug:
            request = self._router.last_request
            if request is None:
                output.write_line("no request")
            else:
                output.write_line(
                    json.dumps(request.to_dict(), indent=2, ensure_ascii=False)
                )
        if result.message:
            style = None if result.ok else "error"
            output.write_line(result.message, style=style)
        if result.action == "exit":
            self.app.exit()
        output.write_line("")
        output.scroll_end()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        input_widget = self.query_one("#command-input", Input)
        raw = event.value
        input_widget.value = ""
        self._handle_command(raw)