"""Textual screens for Jarvis-FOSS."""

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


class MainScreen(Screen):
    """Main application screen: home hero, output log, input bar, key hints."""

    BINDINGS = [
        Binding("ctrl+l", "clear", "Clear", show=True),
        Binding("ctrl+c", "quit", "Quit", priority=True),
        Binding("ctrl+q", "quit", "Quit", show=True),
    ]

    def __init__(self, router: CommandRouter, platform: Platform) -> None:
        super().__init__(classes="home")
        self._router = router
        self._platform = platform
        self._is_home = True

    def compose(self):
        yield Vertical(
            Static(build_logo(0), id="logo"),
            Static(f"v{__version__}", id="version"),
            id="home-hero",
        )
        yield OutputLog(id="output")
        yield Container(
            Input(placeholder="Type a command... (help)", id="command-input"),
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
        self.query_one("#output", OutputLog).clear()
        self._show_home()

    @work
    async def _handle_command(self, raw: str) -> None:
        """Run a command in a background worker so the UI stays responsive."""
        output = self.query_one("#output", OutputLog)
        result = await self._router.execute(raw)
        if result.action == "clear":
            output.clear()
            self._show_home()
            return

        self._show_output()
        output.write_line(f"> {raw}")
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
