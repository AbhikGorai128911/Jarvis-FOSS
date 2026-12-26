"""Textual screens for Jarvis-FOSS."""

from jarvis_foss.core.models import BatteryInfo
from jarvis_foss.core.router import CommandRouter
from jarvis_foss.platforms.base import Platform
from jarvis_foss.tui.widgets import Header, KeyHints, OutputLog, StatusPanel

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Container
from textual.screen import Screen
from textual.widgets import Input


class MainScreen(Screen):
    """Main application screen: header, status, output, input, key hints."""

    BINDINGS = [
        Binding("ctrl+l", "clear", "Clear output"),
        Binding("ctrl+c", "quit", "Exit"),
    ]

    CSS = """
    MainScreen {
        layout: vertical;
    }
    Container {
        height: 1fr;
    }
    """

    def __init__(self, router: CommandRouter, platform: Platform) -> None:
        super().__init__()
        self._router = router
        self._platform = platform

    def compose(self) -> ComposeResult:
        yield Header()
        yield StatusPanel()
        yield OutputLog(id="output")
        yield Container(Input(placeholder="> ", id="command-input"))
        yield KeyHints()

    def on_mount(self) -> None:
        self.query_one("#command-input", Input).focus()
        self._tick = self.set_interval(1.0, self._tick_time)
        self._tick_time()

    def _tick_time(self) -> None:
        status = self.query_one(StatusPanel)
        status.set_time_only()

    def on_battery_updated(self, info: BatteryInfo) -> None:
        self.query_one(StatusPanel).set_battery(info)

    async def _handle_command(self, raw: str) -> None:
        output = self.query_one("#output", OutputLog)
        if raw.strip().lower() == "clear":
            output.clear()
            self.query_one(StatusPanel).set_time_only()
            return

        result = await self._router.execute(raw)
        output.write_line(f"> {raw}")
        if result.message:
            style = None if result.ok else "error"
            output.write_line(result.message, style=style)
        if result.action == "exit":
            self.app.exit()
        output.write_line("")
        output.scroll_end()

    async def on_input_submitted(self, event: Input.Submitted) -> None:
        input_widget = self.query_one("#command-input", Input)
        raw = event.value
        input_widget.value = ""
        await self._handle_command(raw)
