"""Textual screens for Jarvis-FOSS."""

import json

from jarvis_foss import __version__
from jarvis_foss.core.router import CommandRouter
from jarvis_foss.platforms.base import Platform
from jarvis_foss.tui.bash_screen import BashScreen
from jarvis_foss.tui.slash_menu import (
    CommandInput,
    MessengerMenu,
    MessengerMenuController,
    SlashMenu,
    SlashMenuController,
)
from jarvis_foss.tui.settings import (
    load_default_messenger,
    load_spinner_speed,
    save_default_messenger,
    save_spinner_speed,
)
from jarvis_foss.tui.theme import build_logo
from jarvis_foss.tui.widgets import ActivitySpinner, KeyHints, OutputLog

from textual import work
from textual.binding import Binding
from textual.containers import Container, Vertical
from textual.css.query import NoMatches
from textual.events import Resize
from textual.geometry import Offset
from textual.screen import Screen
from textual.widgets import Input, OptionList, Static

#: Duration (seconds) for the input bar and key hints sliding down.
HOME_SLIDE_DURATION = 0.25

#: /help text listing both app and backend commands.
#: Every line fits within 40 columns.
HELP_TEXT = (
    "App commands (type /command):\n"
    "  /help   Show this help\n"
    "  /bash   Open a bash shell\n"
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
    "  toast <text>  Show toast\n"
    "  notify <text>  Show notification\n"
    "  say <text>    Speak text aloud\n"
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
    "  light level   Show light in lux\n"
    "  compass       Heading + direction\n"
    "  accelerometer x, y, z m/s²\n"
    "  magnetometer  x, y, z, total µT\n"
    "  network       Mobile network status\n"
    "  location      Get device location\n"
    "  contacts      List contact names\n"
    "  contacts <name>  Find contact number\n"
    "  call <name|number>  Phone call\n"
    "  (also: phone, ring)\n"
    "  sms <name|number> [message]  Send SMS\n"
    "  (also: text, send sms)\n"
    "  message <name|number> [text]  Pick app\n"
    "  (also: msg, tell, whatsapp)\n"
    "  notifications   List notifications\n"
    "  notification [text]  List or notify\n"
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
        super().__init__(classes="home jarvis-main")
        self._router = router
        self._platform = platform
        self._is_home = True
        self._debug = False
        self._submit_seq = 0
        self._bash_history: list[str] = []
        self._slide_token = 0
        self._slide_in_progress = False
        self._spinner_speed = load_spinner_speed()
        self._default_messenger = load_default_messenger()
        self._router.default_messenger = self._default_messenger
        self._messenger = MessengerMenuController()
        self._slash = SlashMenuController(
            lambda: self._spinner_speed,
            self._save_spinner_speed,
            self._preview_spinner_speed,
            self._restore_spinner_speed,
            lambda: self._default_messenger,
            self._save_default_messenger,
        )

    def compose(self):
        yield Vertical(
            Static(build_logo(0), id="logo"),
            Static(f"v{__version__}", id="version"),
            id="home-hero",
        )
        yield OutputLog(id="output")
        yield SlashMenu(id="slash-menu")
        yield MessengerMenu(id="messenger-menu")
        yield Container(
            CommandInput(
                placeholder="Type a command... (/help)", id="command-input"
            ),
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
        if self._slash.active:
            self.query_one("#slash-menu", SlashMenu).update_max_rows(
                self._slash_max_list_rows()
            )
        if self._messenger.active:
            self.query_one("#messenger-menu", MessengerMenu).update_max_rows(
                self._messenger_max_list_rows()
            )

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
        try:
            spinner = self.query_one("#activity-spinner", ActivitySpinner)
        except NoMatches:
            return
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
            (input_bar, Offset(0, home_input.y - final_input_y)),
            (hints, Offset(0, home_hints.y - final_hints_y)),
        )
        for widget, start_offset in start_offsets:
            widget.offset = start_offset
            widget.animate(
                "offset",
                Offset(0, 0),
                duration=HOME_SLIDE_DURATION,
                easing="linear",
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
        self._slash.close()
        self._sync_slash_menu()
        self._messenger.close()
        self._sync_messenger_menu()
        self._router.clear_session()
        self.query_one("#activity-spinner", ActivitySpinner).reset()
        self.query_one("#output", OutputLog).clear()
        self._show_home()

    def _save_default_messenger(self, value: str) -> str | None:
        self._default_messenger = value
        self._router.default_messenger = value
        return save_default_messenger(value)

    def _save_spinner_speed(self, level: int) -> str | None:
        self._spinner_speed = level
        spinner = self.query_one("#activity-spinner", ActivitySpinner)
        spinner.set_speed_level(level)
        error = save_spinner_speed(level)
        spinner.preview_once()
        return error

    def _preview_spinner_speed(self, level: int) -> None:
        spinner = self.query_one("#activity-spinner", ActivitySpinner)
        spinner.set_speed_level(level)
        spinner.preview_once()

    def _restore_spinner_speed(self, level: int) -> None:
        spinner = self.query_one("#activity-spinner", ActivitySpinner)
        spinner.set_speed_level(level)

    def _slash_max_list_rows(self) -> int:
        height = self.size.height or self.app.size.height or 20
        # Keep the 3-row input bar, 2-row key hints, and 1-row preview.
        # On the output screen the log keeps at least one visible row.
        reserved = 6 if self._is_home else 7
        return max(1, min(14, height - reserved))

    def _messenger_max_list_rows(self) -> int:
        return self._slash_max_list_rows()

    def _sync_messenger_menu(self) -> None:
        menu = self.query_one("#messenger-menu", MessengerMenu)
        if not self._messenger.active:
            menu.hide()
            self.remove_class("messenger-open")
            return
        self.add_class("messenger-open")
        menu.update_view(
            self._messenger.rows,
            self._messenger.highlighted,
            self._messenger.preview_text,
            self._messenger_max_list_rows(),
        )

    def _sync_messenger_menu_highlight(self) -> None:
        menu = self.query_one("#messenger-menu", MessengerMenu)
        menu.update_highlight(
            self._messenger.highlighted,
            self._messenger.preview_text,
        )

    def _open_messenger_menu(self) -> None:
        self._slash.close()
        self._sync_slash_menu()
        self._messenger.open()
        input_widget = self.query_one("#command-input", CommandInput)
        input_widget.value = ""
        input_widget.cursor_position = 0
        input_widget.focus()
        self._sync_messenger_menu()

    def _cancel_messenger_menu(self) -> None:
        self._messenger.close()
        self._sync_messenger_menu()
        input_widget = self.query_one("#command-input", CommandInput)
        input_widget.value = ""
        input_widget.cursor_position = 0
        input_widget.focus()
        result = self._router.cancel_pending()
        if result is not None and result.message:
            output = self.query_one("#output", OutputLog)
            output.write_line(result.message)
            output.scroll_end()

    def _sync_slash_menu(self) -> None:
        menu = self.query_one("#slash-menu", SlashMenu)
        if not self._slash.active:
            menu.hide()
            self.remove_class("slash-open")
            return
        self.add_class("slash-open")
        menu.update_view(
            self._slash.rows,
            self._slash.highlighted,
            self._slash.preview_text,
            self._slash_max_list_rows(),
        )

    def _sync_slash_menu_highlight(self) -> None:
        """Update only the highlighted row and preview; no list rebuild."""
        menu = self.query_one("#slash-menu", SlashMenu)
        menu.update_highlight(
            self._slash.highlighted,
            self._slash.preview_text,
        )

    def _ensure_menu_input_context(self) -> None:
        input_widget = self.query_one("#command-input", CommandInput)
        if self._slash.active and self._slash.node != "root":
            if input_widget.value != "/":
                input_widget.value = "/"
            input_widget.cursor_position = len(input_widget.value)
        input_widget.focus()

    def _handle_select_result(self, result) -> None:
        if not result.handled:
            return
        input_widget = self.query_one("#command-input", CommandInput)
        if result.kind == "messenger":
            input_widget.value = ""
            input_widget.cursor_position = 0
            self._messenger.close()
            self._sync_messenger_menu()
            self._run_command_text(result.text)
            return
        if result.kind == "app":
            input_widget.value = ""
            input_widget.cursor_position = 0
            self._sync_slash_menu()
            raw = f"/{result.text}"
            self._run_command_text(raw)
            return
        self._ensure_menu_input_context()
        self._sync_slash_menu()

    def slash_move(self, delta: int) -> bool:
        if self._messenger.active:
            moved = self._messenger.move(delta)
            if moved:
                input_widget = self.query_one("#command-input", CommandInput)
                input_widget.focus()
                self._sync_messenger_menu_highlight()
            return moved
        if not self._slash.active:
            return False
        moved = self._slash.move(delta)
        if moved:
            self._ensure_menu_input_context()
            # Only the highlight/scroll changed; do not rebuild the list.
            self._sync_slash_menu_highlight()
        return moved

    def slash_escape(self) -> bool:
        if self._messenger.active:
            self._cancel_messenger_menu()
            return True
        if not self._slash.active:
            return False
        if self._slash.node == "root":
            self._slash.close()
            input_widget = self.query_one("#command-input", CommandInput)
            input_widget.value = ""
            input_widget.focus()
            self._sync_slash_menu()
            return True
        self._slash.back()
        self._ensure_menu_input_context()
        self._sync_slash_menu()
        return True

    def slash_submit(self) -> bool:
        if self._messenger.active:
            result = self._messenger.select_highlighted()
            if not result.handled:
                return False
            self._handle_select_result(result)
            return True
        if not self._slash.active:
            return False
        result = self._slash.select_highlighted()
        if not result.handled:
            return False
        self._handle_select_result(result)
        return True

    def slash_select_key(self, key: str | None) -> None:
        if self._messenger.active:
            result = self._messenger.select_key(key)
            if result.handled:
                self._handle_select_result(result)
            return
        if not self._slash.active:
            return
        result = self._slash.select_key(key)
        if result.handled:
            self._handle_select_result(result)

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id != "command-input":
            return
        value = event.value
        if self._messenger.active:
            if self._messenger.set_filter(value):
                self._sync_messenger_menu()
            return
        if not self._slash.active:
            if value.startswith("/"):
                self._slash.open_root(value[1:])
                self._sync_slash_menu()
            return
        if not value.startswith("/"):
            self._slash.close()
            self._sync_slash_menu()
            return
        if self._slash.node != "root":
            # Submenus only keep the slash in the input for focus/keyboard.
            if value != "/":
                event.input.value = "/"
                event.input.cursor_position = 1
            return
        if self._slash.set_filter(value):
            self._sync_slash_menu()

    def on_option_list_option_selected(
        self, event: OptionList.OptionSelected
    ) -> None:
        self.slash_select_key(event.option.id)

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

            self._slash.close()
            self._sync_slash_menu()
            self._echo_if_late(output, raw, echo_seq)
            if slash_name == "help":
                output.write_line(HELP_TEXT)
            elif slash_name == "debug":
                self._debug = not self._debug
                output.write_line(
                    "Debug mode ON." if self._debug else "Debug mode OFF."
                )
            elif slash_name == "customize":
                self._slash.open_customize()
                input_widget = self.query_one("#command-input", CommandInput)
                input_widget.value = "/"
                input_widget.cursor_position = 1
                input_widget.focus()
                self._sync_slash_menu()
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
            if result.action == "messenger_menu":
                self._open_messenger_menu()
            elif result.action == "exit":
                self.app.exit()
            output.write_line("")
            output.scroll_end()
        finally:
            spinner.remove_command()

    def _run_command_text(self, raw: str) -> None:
        slash_name = self._slash_name(raw)
        if slash_name == "bash":
            # Only a typed /bash gets here; the parser never sees it.
            self.app.push_screen(
                BashScreen(self._bash_history, self._spinner_speed)
            )
            return
        if slash_name == "clear":
            self._clear_to_home()
            return
        if slash_name == "customize":
            self._slash.open_customize()
            input_widget = self.query_one("#command-input", CommandInput)
            input_widget.value = "/"
            input_widget.cursor_position = 1
            input_widget.focus()
            self._sync_slash_menu()
            return
        if self._is_home:
            self._begin_leaving_home()
        else:
            self._show_output()
        self._submit_seq += 1
        echo_seq = self._submit_seq
        if slash_name is None:
            self.query_one("#activity-spinner", ActivitySpinner).add_command()
        output = self.query_one("#output", OutputLog)
        output.write_line(f"> {raw}")
        output.scroll_end()
        self._handle_command(raw, echo_seq)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        input_widget = self.query_one("#command-input", CommandInput)
        raw = event.value
        input_widget.value = ""
        if self._messenger.active:
            self._messenger.close()
            self._sync_messenger_menu()
        if self._slash.active:
            self._slash.close()
            self._sync_slash_menu()
        self._run_command_text(raw)
