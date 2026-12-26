"""Textual screens for Jarvis-FOSS."""

from jarvis_foss.core.router import CommandRouter
from jarvis_foss.platforms.base import Platform
from jarvis_foss.tui.widgets import OutputLog, KeyHints

from textual import work
from textual.binding import Binding
from textual.containers import Container
from textual.screen import Screen
from textual.widgets import Input


class MainScreen(Screen):
    """Main application screen: output, input, key hints."""

    BINDINGS = [
        Binding("ctrl+l", "clear", "Clear output", show=True),
        Binding("ctrl+c", "quit", "Quit", priority=True),
        Binding("ctrl+q", "quit", "Quit", show=True),
    ]

    def __init__(self, router: CommandRouter, platform: Platform) -> None:
        super().__init__()
        self._router = router
        self._platform = platform

    def compose(self):
        yield OutputLog(id="output")
        yield Container(Input(placeholder="> ", id="command-input"), id="input-bar")
        yield KeyHints(id="key-hints")

    def on_mount(self) -> None:
        self.query_one("#command-input", Input).focus()
        self._handle_command("help")

    @work
    async def _handle_command(self, raw: str) -> None:
        """Run a command in a background worker so the UI stays responsive."""
        output = self.query_one("#output", OutputLog)
        result = await self._router.execute(raw)
        output.write_line(f"> {raw}")
        if result.action == "clear":
            output.clear()
        elif result.message:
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