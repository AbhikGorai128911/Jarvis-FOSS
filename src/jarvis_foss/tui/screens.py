"""Textual screens for Jarvis-FOSS."""

import json

from jarvis_foss import __version__
from jarvis_foss.core.router import CommandRouter
from jarvis_foss.platforms.base import Platform
from jarvis_foss.tui.customize import build_customize_menu
from jarvis_foss.tui.settings import (
    load_spinner_speed,
    save_spinner_speed,
    spinner_cycle_seconds,
)
from jarvis_foss.tui.theme import build_logo
from jarvis_foss.tui.widgets import ActivitySpinner, KeyHints, OutputLog

from textual import work
from textual.binding import Binding
from textual.containers import Container, Vertical
from textual.events import Resize
from textual.geometry import Offset
from textual.screen import Screen
from textual.widgets import Input, Static

#: Duration (seconds) for the input bar and key hints sliding down.
HOME_SLIDE_DURATION = 0.25

#: /help text listing both app and backend commands.
#: Every line fits within 40 columns.
HELP_TEXT = (
    "App commands (type /command):\n"
    "  /help   Show this help\n"
    "  /clear  Clear output log\n"
    "  /debug  Toggle debug mode\n"
    "  /customize  Customize app\n"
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
        self._submit_seq = 0
        self._slide_token = 0
        self._slide_in_progress = False
        self._spinner_speed = load_spinner_speed()
        self._menu = build_customize_menu(
            self._menu_values, self._apply_menu_value
        )

    def compose(self):
        yield Vertical(
            Static(build_logo(0), id="logo"),
            Static(f"v{__version__}", id="version"),
            id="home-hero",
        )
        yield OutputLog(id="output")
        yield Container(
            Input(placeholder="Type a command... (/help)", id="command-input"),
            ActivitySpinner(
                speed_level=self._spinner_speed, id="activity-spinner"
            ),
            id="input-bar",
        )
        yield KeyHints(id="key-hints")

    def on_mount(self) -> None:
        self._refresh_logo(self.size.width or self.app.size.width)
        self.query_one("#command-input", Input).focus()

    def on_resize(self, event: Resize) -> None:
        self._refresh_logo(event.size.width)
        spinner = self.query_one("#activity-spinner", ActivitySpinner)
        if spinner.is_animating:
            spinner.refresh()

    def _refresh_logo(self, width: int) -> None:
        self.query_one("#logo", Static).update(build_logo(width))

    def _stop_slide(self) -> None:
        """Stop any slide animation and restore the bars to layout position."""
        self._slide_token += 1
        self._slide_in_progress = False
        for selector in ("#input-bar", "#key-hints"):
            widget = self.query_one(selector)
            self.app.animator.force_stop_animation(widget, "offset")
            widget.offset = (0, 0)

    def _show_home(self) -> None:
        self._stop_slide()
        self._is_home = True
        self.add_class("home")
        self._refresh_logo(self.size.width or self.app.size.width)

    def _show_output(self) -> None:
        if self._is_home:
            self._is_home = False
            self.remove_class("home")

    def _on_slide_complete(self, token: int) -> None:
        if token != self._slide_token or not self._slide_in_progress:
            return
        self._slide_in_progress = False
        spinner = self.query_one("#activity-spinner", ActivitySpinner)
        spinner.set_ready(True)

    def _begin_leaving_home(self) -> None:
        """Hide the hero and slide the input bar and key hints to the bottom."""
        input_bar = self.query_one("#input-bar", Container)
        hints = self.query_one("#key-hints", KeyHints)
        home_input = input_bar.region
        home_hints = hints.region

        self._show_output()

        self._slide_token += 1
        token = self._slide_token
        self._slide_in_progress = True
        spinner = self.query_one("#activity-spinner", ActivitySpinner)
        spinner.set_ready(False)

        screen_height = self.app.size.height
        final_hints_y = screen_height - home_hints.height
        gap = home_hints.y - home_input.bottom
        final_input_y = final_hints_y - gap - home_input.height

        start_offsets = (
            (input_bar, Offset(home_input.x, home_input.y - final_input_y)),
            (hints, Offset(home_hints.x, home_hints.y - final_hints_y)),
        )
        for widget, start_offset in start_offsets:
            widget.offset = start_offset
            widget.animate(
                "offset",
                Offset(0, 0),
                duration=HOME_SLIDE_DURATION,
                on_complete=(
                    (lambda token=token: self._on_slide_complete(token))
                    if widget is input_bar
                    else None
                ),
            )

    @staticmethod
    def _slash_name(raw: str) -> str | None:
        if not raw.strip().startswith("/"):
            return None
        stripped = raw.strip().lstrip("/").strip()
        return stripped.split()[0].lower() if stripped else ""

    def _clear_to_home(self) -> None:
        self._menu.close()
        self._router.clear_session()
        self.query_one("#activity-spinner", ActivitySpinner).reset()
        self.query_one("#output", OutputLog).clear()
        self._show_home()

    def _menu_values(self) -> dict[str, object]:
        return {"spinner_speed": self._spinner_speed}

    def _apply_menu_value(self, key: str, value: int) -> list[str]:
        if key != "spinner_speed":
            return ["  Unknown setting."]
        self._spinner_speed = value
        spinner = self.query_one("#activity-spinner", ActivitySpinner)
        spinner.set_speed_level(value)
        error = save_spinner_speed(value)
        seconds = spinner_cycle_seconds(value)
        lines = [f"  Spinner speed set to {value} ({seconds:.1f}s)."]
        if error:
            lines.append(f"  {error}")
        spinner.preview_once()
        return lines

    def _write_menu_lines(self, output: OutputLog, lines: list[str]) -> None:
        for line in lines:
            output.write_line(line)
        output.scroll_end()

    def _handle_menu_input(self, raw: str, output: OutputLog) -> None:
        self._write_menu_lines(output, self._menu.handle(raw))
        output.write_line("")
        output.scroll_end()

    def _echo_if_late(
        self, output: OutputLog, raw: str, echo_seq: int
    ) -> None:
        """Re-print the prompt echo when another command was typed after it."""
        if self._submit_seq > echo_seq:
            output.write_line(f"> {raw}")

    def action_clear(self) -> None:
        """Clear output log and bring the home logo back."""
        self._clear_to_home()

    @work
    async def _handle_command(self, raw: str, echo_seq: int) -> None:
        """Run a command in a background worker so the UI stays responsive.

        Slash commands (/help, /clear, /debug, /exit) are handled by the TUI
        itself and never reach the parser or router. Everything else goes to
        the backend router.
        """
        output = self.query_one("#output", OutputLog)
        slash_name = self._slash_name(raw)

        if slash_name is not None:
            if slash_name == "clear":
                self._clear_to_home()
                return

            self._menu.close()
            self._echo_if_late(output, raw, echo_seq)
            if slash_name == "help":
                output.write_line(HELP_TEXT)
            elif slash_name == "debug":
                self._debug = not self._debug
                output.write_line(
                    "Debug mode ON." if self._debug else "Debug mode OFF."
                )
            elif slash_name == "customize":
                self._write_menu_lines(output, self._menu.open())
            elif slash_name == "exit":
                self.app.exit()
            else:
                output.write_line(UNKNOWN_SLASH_ERROR)
            output.write_line("")
            output.scroll_end()
            return

        spinner = self.query_one("#activity-spinner", ActivitySpinner)
        try:
            result = await self._router.execute_raw(raw)
            if result.action == "clear":
                self._clear_to_home()
                return

            self._echo_if_late(output, raw, echo_seq)
            if self._debug:
                request = self._router.last_request
                if request is None:
                    output.write_line("no request")
                else:
                    output.write_line(
                        json.dumps(
                            request.to_dict(), indent=2, ensure_ascii=False
                        )
                    )
            if result.message:
                style = None if result.ok else "error"
                output.write_line(result.message, style=style)
            if result.action == "exit":
                self.app.exit()
            output.write_line("")
            output.scroll_end()
        finally:
            spinner.remove_command()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        input_widget = self.query_one("#command-input", Input)
        raw = event.value
        input_widget.value = ""
        slash_name = self._slash_name(raw)

        if slash_name is not None and self._menu.active:
            self._menu.close()

        if slash_name == "clear":
            self._clear_to_home()
            return

        self._submit_seq += 1
        echo_seq = self._submit_seq

        if slash_name is None and self._menu.active:
            if self._is_home:
                self._begin_leaving_home()
            else:
                self._show_output()
            output = self.query_one("#output", OutputLog)
            output.write_line(f"> {raw}")
            output.scroll_end()
            self._handle_menu_input(raw, output)
            return

        if self._is_home:
            self._begin_leaving_home()
        else:
            self._show_output()

        if slash_name is None:
            self.query_one("#activity-spinner", ActivitySpinner).add_command()

        output = self.query_one("#output", OutputLog)
        output.write_line(f"> {raw}")
        output.scroll_end()
        self._handle_command(raw, echo_seq)