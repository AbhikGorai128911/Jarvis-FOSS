"""Textual screens for Jarvis-FOSS."""

import asyncio
import json
from time import monotonic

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
from jarvis_foss.tui.orb import (
    fit_orb_canvas,
    normalize_orb_mode,
    orb_preferred_scale,
)
from jarvis_foss.tui.settings import (
    DEFAULT_ORB_DURATION,
    load_default_messenger,
    load_local_model,
    load_orb_animation,
    load_orb_duration,
    load_spinner_speed,
    normalize_orb_duration,
    save_default_messenger,
    save_local_model,
    save_orb_animation,
    save_orb_duration,
    save_spinner_speed,
)
from jarvis_foss.tui.theme import PALETTE, build_logo
from jarvis_foss.tui.widgets import (
    ActivitySpinner,
    KeyHints,
    Orb,
    OFFSET_SLIDE_STEPS,
    ORB_FRAME_INTERVAL,
    ORB_THINKING_FRAME_INTERVAL,
    OrbDurationSlider,
    OutputLog,
    STATUS_BAR_HEIGHT,
    StatusBar,
    ThrottledOffsetMixin,
    format_clock,
)

from textual import work
from textual.binding import Binding
from textual.containers import Container, Vertical
from textual.css.query import NoMatches
from textual.events import Resize, ScreenResume, ScreenSuspend
from textual.geometry import Offset, Region
from textual.screen import Screen
from textual.timer import Timer
from rich.cells import cell_len
from textual.widgets import Input, OptionList, Static

#: Duration (seconds) for the input bar and key hints sliding down.
HOME_SLIDE_DURATION = 0.25
#: Number of slide steps and visible positions (start + steps).
HOME_SLIDE_STEPS = OFFSET_SLIDE_STEPS
HOME_SLIDE_POSITIONS = HOME_SLIDE_STEPS + 1
HOME_SLIDE_FRAMES = HOME_SLIDE_POSITIONS

#: How long the captured banner pixels take to shrink into the orb.
ORB_SHRINK_DURATION = 0.4
#: Number of shrink steps; frame 0 is drawn on Enter, so there
#: are ``ORB_SHRINK_STEPS + 1`` (9) visible shrink frames.
ORB_SHRINK_STEPS = 8
ORB_SHRINK_FRAMES = ORB_SHRINK_STEPS + 1
#: How long the orb plays at full size where the banner was.
ORB_PLAY_DURATION = 1.0
#: How long the orb takes to fly into the centre of the status bar.
ORB_FLY_DURATION = 0.4
#: Frame interval for the orb flight (20 fps, matching the orb drawing).
ORB_STEP_INTERVAL = 0.05
#: Relative scale of the orb when it reaches the status bar.
ORB_FLY_END_SCALE = 0.24
#: How often the status-bar clock is refreshed.
CLOCK_REFRESH_SECONDS = 1.0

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


class SlideBar(ThrottledOffsetMixin, Container):
    """Input bar container whose offset slide is layout-throttled."""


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
        self._slide_completing_token: int | None = None
        self._paint_epoch = 0
        self._spinner_speed = load_spinner_speed()
        self._default_messenger = load_default_messenger()
        self._orb_animation = load_orb_animation()
        self._local_model = load_local_model()
        self._model_thinking = False
        self._router.default_messenger = self._default_messenger
        self._router.local_model_enabled = self._local_model
        self._router.set_local_model_callbacks(
            self._begin_model_thinking, self._end_model_thinking
        )
        self._messenger = MessengerMenuController()
        self._slash = SlashMenuController(
            lambda: self._spinner_speed,
            self._save_spinner_speed,
            self._preview_spinner_speed,
            self._restore_spinner_speed,
            lambda: self._default_messenger,
            self._save_default_messenger,
            lambda: self._orb_animation,
            self._save_orb_animation,
            lambda: self._orb_duration,
            self._save_orb_duration,
            lambda: self._local_model,
            self._save_local_model,
        )
        self._orb_duration = load_orb_duration()
        self._orb_token = 0
        self._orb_task: asyncio.Task[None] | None = None
        self._clock_timer: Timer | None = None
        self._orb_start_center: tuple[float, float] = (0.0, 0.0)
        self._orb_full_scale = 1.0
        self._orb_canvas: tuple[int, int] = (24, 12)
        self._banner_cells: list[list[object]] = []
        self._banner_screen_pos: tuple[int, int] = (0, 0)

    def _compositor_refresh(self) -> None:
        super()._compositor_refresh()
        self._paint_epoch += 1

    def compose(self):
        yield Vertical(
            Static(build_logo(0), id="logo"),
            Static(f"v{__version__}", id="version"),
            id="home-hero",
        )
        yield StatusBar(id="status-bar")
        yield OutputLog(id="output")
        yield SlashMenu(id="slash-menu")
        yield MessengerMenu(id="messenger-menu")
        yield SlideBar(
            CommandInput(
                placeholder="Type a command... (/help)", id="command-input"
            ),
            ActivitySpinner(
                speed_level=self._spinner_speed, id="activity-spinner"
            ),
            id="input-bar",
        )
        yield KeyHints(id="key-hints")
        yield Orb(id="orb")
        yield Static(id="echo-shield", markup=False)

    def _update_compact_class(self) -> None:
        height = self.app.size.height or self.size.height or 20
        self.set_class(height <= 8, "compact")

    def on_mount(self) -> None:
        self._update_compact_class()
        self._refresh_logo(self.size.width or self.app.size.width)
        self.query_one("#command-input", Input).focus()

    def on_unmount(self) -> None:
        """Stop timers and animations."""
        self._router.set_local_model_callbacks(None, None)
        self._stop_slide()
        self._stop_orb_task()
        self._stop_clock()

    def on_resize(self, event: Resize) -> None:
        self._update_compact_class()
        self._refresh_logo(event.size.width)
        was_sliding = self._slide_in_progress
        self._stop_slide()
        spinner = self.query_one("#activity-spinner", ActivitySpinner)
        if was_sliding:
            spinner.set_ready(True)
        if spinner.is_animating:
            spinner.refresh()
        if self._slash.active:
            menu = self.query_one("#slash-menu", SlashMenu)
            menu.set_orb_preview(
                self._slash.orb_preview_mode, self._orb_preview_rows()
            )
            menu.update_max_rows(self._slash_max_list_rows())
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
        self._slide_completing_token = None
        for selector in ("#input-bar", "#key-hints"):
            try:
                widget = self.query_one(selector)
            except NoMatches:
                continue
            self.app.animator.force_stop_animation(widget, "offset")
            widget.offset = (0, 0)

    def _show_home(self) -> None:
        self._stop_slide()
        self._stop_orb_task()
        self._is_home = True
        self.add_class("home")
        self._refresh_logo(self.size.width or self.app.size.width)
        self._stop_clock()
        try:
            status_bar = self.query_one("#status-bar", StatusBar)
        except NoMatches:
            return
        status_bar.reset()

    def _show_output(self) -> None:
        if self._is_home:
            self._is_home = False
            self.remove_class("home")

    def _on_slide_complete(self, token: int) -> None:
        if (
            token != self._slide_token
            or not self._slide_in_progress
            or self._slide_completing_token == token
        ):
            return
        self._slide_completing_token = token
        for selector in ("#input-bar", "#key-hints"):
            try:
                widget = self.query_one(selector)
            except NoMatches:
                continue
            self.app.animator.force_stop_animation(widget, "offset")
            widget.offset = Offset(0, 0)
        # Wait for the docked layout to be applied before reporting the slide
        # finished, so widget.region is already at the final row.
        self.call_after_refresh(self._finish_slide, token)

    def _finish_slide(self, token: int) -> None:
        if token != self._slide_token or not self._slide_in_progress:
            return
        self._slide_in_progress = False
        self._slide_completing_token = None
        try:
            spinner = self.query_one("#activity-spinner", ActivitySpinner)
        except NoMatches:
            return
        spinner.set_ready(True)

    def _remember_home_center(self) -> None:
        """Cache the banner centre/cells while the home hero is laid out."""
        if not self._is_home:
            return
        self._capture_banner_pixels()

    @staticmethod
    def _style_rgb(style) -> tuple[int, int, int]:
        """Extract an RGB colour from a Rich style (fallback: app text)."""
        color = getattr(style, "color", None)
        if color is not None:
            try:
                triplet = color.get_truecolor()
            except Exception:
                triplet = getattr(color, "triplet", None)
            if triplet is not None:
                return (triplet.red, triplet.green, triplet.blue)
        value = PALETTE["text"].lstrip("#")
        return (
            int(value[0:2], 16),
            int(value[2:4], 16),
            int(value[4:6], 16),
        )

    def _capture_banner_pixels(self) -> bool:
        """Capture the rendered JARVIS-FOSS cells and screen position.

        Keeps the previous capture when the logo is currently hidden (for
        example while the slash menu is open) so the shrink animation
        still starts from the real banner pixels.
        """
        try:
            logo = self.query_one("#logo", Static)
        except NoMatches:
            return False
        if not logo.display:
            return False
        region = logo.region
        if region.width <= 0 or region.height <= 0:
            return False
        width = region.width
        height = region.height
        rows: list[list[object]] = []
        try:
            strips = logo.render_lines(Region(0, 0, width, height))
        except Exception:
            strips = []
        for strip in strips:
            cells: list[object] = [None] * width
            col = 0
            for text, style, control in strip:
                if control:
                    continue
                rgb = self._style_rgb(style)
                for char in text:
                    if col >= width:
                        break
                    char_width = cell_len(char)
                    if char_width == 0:
                        continue
                    if char != " " and not char.isspace():
                        cells[col] = (char, rgb, None)
                    col += max(1, char_width)
                if col >= width:
                    break
            rows.append(cells)
        if not any(cell is not None for row in rows for cell in row):
            # Fallback: use the plain banner text at the logo's centre.
            plain = build_logo(width).plain.splitlines() or ["JARVIS-FOSS"]
            rows = []
            accent = self._style_rgb(None)
            for line in plain:
                cells = [None] * width
                start = max(0, (width - len(line)) // 2)
                for offset, char in enumerate(line):
                    if char != " ":
                        cells[start + offset] = (char, accent, None)
                rows.append(cells)

        used_rows = [
            y
            for y, row in enumerate(rows)
            if any(cell is not None for cell in row)
        ]
        if not used_rows:
            return False
        min_row = min(used_rows)
        max_row = max(used_rows)
        used_cols = [
            x
            for y in range(min_row, max_row + 1)
            for x, cell in enumerate(rows[y])
            if cell is not None
        ]
        min_col = min(used_cols)
        max_col = max(used_cols)
        banner_x = region.x + min_col
        banner_y = region.y + min_row
        banner_w = max_col - min_col + 1
        banner_h = max_row - min_row + 1
        center_y = banner_y + banner_h / 2.0
        self._orb_start_center = (
            banner_x + banner_w / 2.0,
            center_y,
        )
        self._banner_cells = [
            list(row[min_col : max_col + 1])
            for row in rows[min_row : max_row + 1]
        ]
        self._banner_screen_pos = (banner_x, banner_y)
        return True

    def _orb_geometry_for_screen(self, mode: str) -> tuple[float, int, int]:
        width = self.size.width or self.app.size.width or 40
        height = self.size.height or self.app.size.height or 20
        preferred = orb_preferred_scale(width, height)
        max_cols = max(8, width - 2)
        # The orb starts centred on the banner. Keep the whole canvas on
        # screen above that centre so the top is never clipped, and shrink
        # further on short screens.
        center_y = self._orb_start_center[1]
        if center_y <= 0:
            center_y = (self.app.size.height or height) / 2.0
        rows_above = max(1, int(center_y * 2) + 1)
        max_rows = max(1, min(height - 1, rows_above))
        return fit_orb_canvas(mode, preferred, max_cols, max_rows)

    def _place_orb_center(
        self,
        orb: Orb,
        center_x: float,
        center_y: float,
        cols: int,
        rows: int,
    ) -> None:
        left = int(round(center_x - cols / 2.0))
        top = int(round(center_y - rows / 2.0))
        origin = self.content_region
        orb.offset = Offset(left - origin.x, top - origin.y)

    def _begin_leaving_home(self, raw: str = "") -> None:
        """Start the orb sequence and slide the input bar down."""
        self._stop_orb_task()
        self._stop_slide()
        # Measure the home geometry while the hero is still laid out;
        # _show_output() removes it from the layout.
        hero = self.query_one("#home-hero")
        input_bar = self.query_one("#input-bar", Container)
        hints = self.query_one("#key-hints", KeyHints)
        home_input = input_bar.region
        home_hints = hints.region
        screen_height = self.app.size.height or self.size.height or 20
        gap = max(0, home_hints.y - home_input.bottom)
        final_hints_y = screen_height - home_hints.height
        final_input_y = final_hints_y - gap - home_input.height
        start_input_offset = Offset(0, home_input.y - final_input_y)
        start_hints_offset = Offset(0, home_hints.y - final_hints_y)
        self._capture_banner_pixels()
        if not self._banner_cells:
            hero_region = hero.region
            if hero_region.width > 0 and hero_region.height > 0:
                self._orb_start_center = (
                    hero_region.x + hero_region.width / 2.0,
                    hero_region.y + hero_region.height / 2.0,
                )
            elif self._orb_start_center == (0.0, 0.0):
                width = self.size.width or self.app.size.width or 40
                height = self.size.height or self.app.size.height or 20
                self._orb_start_center = (width / 2.0, height / 2.0)
            self._banner_screen_pos = (
                int(round(self._orb_start_center[0] - 6)),
                int(round(self._orb_start_center[1])),
            )
            plain = "JARVIS-FOSS"
            accent = self._style_rgb(None)
            self._banner_cells = [
                [(char, accent, None) for char in plain]
            ]

        # Switch at once to the final layout: the hero is hidden, the output
        # and status bar appear, and the input bar/key hints are docked at the
        # bottom.  Their negative offset then draws them at the old home
        # position while animating back to Offset(0, 0), which is the resting
        # state and cannot drift on later relayouts.
        self._show_output()
        status_bar = self.query_one("#status-bar", StatusBar)
        status_bar.set_reveal("hidden")
        self._start_clock()
        self.refresh(layout=True)

        self._slide_token += 1
        token = self._slide_token
        self._slide_in_progress = True
        spinner = self.query_one("#activity-spinner", ActivitySpinner)
        spinner.set_ready(False)
        self._start_slide(
            token, start_input_offset, start_hints_offset
        )
        self._start_orb_animation(raw)

    def _start_slide(
        self, token: int, input_offset: Offset, hints_offset: Offset
    ) -> None:
        """Animate the home-position offsets back to zero.

        The widgets are already in the final docked layout; only their offset
        changes.  Zero offset is the resting state.
        """
        if token != self._slide_token or not self._slide_in_progress:
            return
        input_bar = self.query_one("#input-bar", Container)
        hints = self.query_one("#key-hints", KeyHints)
        input_bar.offset = input_offset
        hints.offset = hints_offset
        input_bar.animate(
            "offset",
            Offset(0, 0),
            duration=HOME_SLIDE_DURATION,
            easing="linear",
            on_complete=lambda token=token: self._on_slide_complete(token),
        )
        hints.animate(
            "offset",
            Offset(0, 0),
            duration=HOME_SLIDE_DURATION,
            easing="linear",
        )

    def _start_orb_animation(self, raw: str) -> None:
        """Show the captured banner and start shrink -> play -> flight."""
        orb = self.query_one("#orb", Orb)
        shield = self.query_one("#echo-shield", Static)
        mode = normalize_orb_mode(self._orb_animation)
        scale, orb_cols, orb_rows = self._orb_geometry_for_screen(mode)
        self._orb_full_scale = scale
        self._orb_canvas = (orb_cols, orb_rows)
        start_x, start_y = self._orb_start_center
        banner = self._banner_cells
        banner_w = len(banner[0]) if banner else 0
        banner_h = len(banner)
        width = self.size.width or self.app.size.width or 40
        max_cols = max(8, width - 2)
        shrink_cols = min(max_cols, max(orb_cols, banner_w))
        height = self.size.height or self.app.size.height or 20
        shrink_rows = max(orb_rows, banner_h)
        shrink_rows = max(1, min(height, shrink_rows))
        canvas_left = int(round(start_x - shrink_cols / 2.0))
        canvas_top = int(round(start_y - shrink_rows / 2.0))
        banner_left, banner_top = self._banner_screen_pos
        banner_offset = (banner_left - canvas_left, banner_top - canvas_top)
        orb_left = int(round(start_x - orb_cols / 2.0)) - canvas_left
        orb_top = int(round(start_y - orb_rows / 2.0)) - canvas_top
        orb.show_shrink(
            mode,
            scale,
            shrink_cols,
            shrink_rows,
            banner,
            banner_offset,
            orb_cols,
            orb_rows,
            (orb_left, orb_top),
        )
        self._place_orb_center(
            orb, start_x, start_y, shrink_cols, shrink_rows
        )
        shield.offset = Offset(0, STATUS_BAR_HEIGHT)
        shield.update(f"> {raw}" if raw else "")
        shield.display = True
        self._orb_token += 1
        token = self._orb_token
        self._orb_task = asyncio.create_task(self._orb_animate(token))
        self.refresh(layout=True)

    async def _orb_animate(self, token: int) -> None:
        """Shrink the banner into the orb, play it, then fly to the bar."""
        orb = self.query_one("#orb", Orb)
        shield = self.query_one("#echo-shield", Static)
        status_bar = self.query_one("#status-bar", StatusBar)
        start_x, start_y = self._orb_start_center
        full_scale = self._orb_full_scale
        cols, rows = self._orb_canvas
        mode = normalize_orb_mode(self._orb_animation)
        end_scale = full_scale * ORB_FLY_END_SCALE
        progress = 0.0
        try:
            # 1. Banner pixels visibly shrink towards their centre and
            #    become the first frame of the chosen orb animation.
            rule = self._orb_token
            start_time = monotonic()
            # Make sure the initial frame (progress 0) is painted before
            # moving on to the first shrink shape.
            await self.wait_for_refresh()
            if token != self._orb_token or token != rule:
                return
            for step in range(1, ORB_SHRINK_STEPS + 1):
                target_time = (
                    start_time
                    + ORB_SHRINK_DURATION
                    * step
                    / ORB_SHRINK_STEPS
                )
                delay = target_time - monotonic()
                if delay > 0:
                    await asyncio.sleep(delay)
                if token != self._orb_token or token != rule:
                    return
                if step < ORB_SHRINK_STEPS:
                    orb.set_shrink_progress(step / ORB_SHRINK_STEPS)
                else:
                    orb.show(mode, full_scale, cols, rows)
                    self._place_orb_center(
                        orb, start_x, start_y, cols, rows
                    )
                # Advance one shape per painted frame even when redraws are
                # slower than the nominal 50ms step interval.
                await self.wait_for_refresh()
                if token != self._orb_token or token != rule:
                    return

            # 2. Play the chosen animation at full size.  The runtime value
            # comes from /customize; the module constant remains the default
            # (and lets tests override the default without touching settings).
            play_duration = (
                ORB_PLAY_DURATION
                if ORB_PLAY_DURATION != DEFAULT_ORB_DURATION
                else self._orb_duration
            )
            play_start = monotonic()
            remaining = play_duration - (monotonic() - play_start)
            if remaining > 0:
                # The orb repaints itself on its frame timer; sleeping in
                # one shot avoids waking the event loop every 50ms.
                await asyncio.sleep(remaining)
            if token != self._orb_token or token != rule:
                return

            # 3. Fly into the centre of the status bar while shrinking.
            flight_start = monotonic()
            while True:
                elapsed = monotonic() - flight_start
                progress = min(1.0, elapsed / ORB_FLY_DURATION)
                eased = progress * progress * (3.0 - 2.0 * progress)
                origin = self.content_region
                target_x = origin.x + origin.width / 2.0
                target_y = origin.y + STATUS_BAR_HEIGHT / 2.0
                x = start_x + (target_x - start_x) * eased
                y = start_y + (target_y - start_y) * eased
                scale = full_scale + (end_scale - full_scale) * eased
                orb.set_pixel_scale(scale)
                self._place_orb_center(orb, x, y, cols, rows)
                if progress >= 1.0:
                    if self._model_thinking:
                        # Keep the orb parked and animating at the status
                        # bar while the local model is still thinking.
                        shield.display = False
                        if not orb.is_animating:
                            orb.show(mode, end_scale, cols, rows)
                            self._place_orb_center(
                                orb, target_x, target_y, cols, rows
                            )
                        break
                    orb.hide()
                    orb.offset = Offset(0, 0)
                    shield.display = False
                    status_bar.set_reveal("full")
                    break
                await asyncio.sleep(
                    ORB_THINKING_FRAME_INTERVAL
                    if self._model_thinking
                    else ORB_STEP_INTERVAL
                )
        except asyncio.CancelledError:
            raise
        finally:
            if token == self._orb_token:
                self._orb_task = None
                if self._model_thinking and orb.display:
                    shield.display = False
                else:
                    orb.hide()
                    orb.offset = Offset(0, 0)
                    shield.display = False

    def _set_thinking_animation_rate(self, thinking: bool) -> None:
        """Limit orb/spinner repaints to <=8 fps while the model thinks."""
        try:
            orb = self.query_one("#orb", Orb)
            orb.set_frame_interval(
                ORB_THINKING_FRAME_INTERVAL
                if thinking
                else ORB_FRAME_INTERVAL
            )
        except NoMatches:
            pass
        try:
            spinner = self.query_one("#activity-spinner", ActivitySpinner)
            spinner.set_thinking(thinking)
        except NoMatches:
            pass

    def _begin_model_thinking(self) -> None:
        """Keep/show the orbiting orb while the local model is thinking."""
        self._model_thinking = True
        self._set_thinking_animation_rate(True)
        if self._orb_task is not None:
            # The home transition is already animating the orb and will
            # keep it parked at the status bar when it sees this flag.
            return
        if self._is_home:
            return
        try:
            orb = self.query_one("#orb", Orb)
            status_bar = self.query_one("#status-bar", StatusBar)
        except NoMatches:
            return
        mode = normalize_orb_mode(self._orb_animation)
        scale, cols, rows = self._orb_geometry_for_screen(mode)
        end_scale = scale * ORB_FLY_END_SCALE
        orb.show(mode, end_scale, cols, rows)
        origin = self.content_region
        target_x = origin.x + origin.width / 2.0
        target_y = origin.y + STATUS_BAR_HEIGHT / 2.0
        self._place_orb_center(orb, target_x, target_y, cols, rows)
        status_bar.set_reveal("hidden")
        self.refresh(layout=True)

    def _end_model_thinking(self) -> None:
        """Hide the parked thinking orb once the model has replied."""
        self._model_thinking = False
        self._set_thinking_animation_rate(False)
        if self._orb_task is not None:
            # The in-flight home transition will finish normally and hide.
            return
        try:
            orb = self.query_one("#orb", Orb)
        except NoMatches:
            return
        if orb.display:
            orb.hide()
            orb.offset = Offset(0, 0)
            self.refresh(layout=True)
        try:
            if not self._is_home:
                self.query_one("#status-bar", StatusBar).set_reveal("full")
        except NoMatches:
            pass

    def _stop_orb_task(self, snap: bool = False) -> None:
        """Stop the orb animation, hiding the orb and echo shield."""
        self._orb_token += 1
        task = self._orb_task
        self._orb_task = None
        if task is not None and not task.done():
            task.cancel()
        try:
            orb = self.query_one("#orb", Orb)
        except NoMatches:
            return
        orb.hide()
        orb.offset = Offset(0, 0)
        try:
            self.query_one("#echo-shield", Static).display = False
        except NoMatches:
            pass
        if snap:
            try:
                self.query_one("#status-bar", StatusBar).set_reveal("full")
            except NoMatches:
                pass

    # ------------------------------------------------------------------
    # Status-bar clock

    def _start_clock(self) -> None:
        """Show the clock at once and refresh it once a second."""
        self._stop_clock()
        try:
            status_bar = self.query_one("#status-bar", StatusBar)
        except NoMatches:
            return
        status_bar.set_clock(format_clock())
        self._clock_timer = self.set_interval(
            CLOCK_REFRESH_SECONDS, self._tick_clock
        )

    def _tick_clock(self) -> None:
        try:
            self.query_one("#status-bar", StatusBar).set_clock(format_clock())
        except NoMatches:
            pass

    def _stop_clock(self) -> None:
        if self._clock_timer is not None:
            self._clock_timer.stop()
            self._clock_timer = None

    # ------------------------------------------------------------------
    # Screen lifecycle: /bash and full-screen programs cover us.

    def _on_screen_suspend(self, event: ScreenSuspend) -> None:
        """Another screen is covering us: pause clock, finish the orb."""
        self._stop_clock()
        self._stop_orb_task(snap=True)

    def _on_screen_resume(self, event: ScreenResume) -> None:
        """We are the top screen again: restart the clock if not home."""
        super()._on_screen_resume(event)
        if not self._is_home:
            self._start_clock()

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
        self._stop_orb_task()
        self._show_home()

    def _save_default_messenger(self, value: str) -> str | None:
        self._default_messenger = value
        self._router.default_messenger = value
        return save_default_messenger(value)

    def _save_local_model(self, value: bool) -> str | None:
        self._local_model = bool(value)
        self._router.local_model_enabled = self._local_model
        error = save_local_model(self._local_model)
        if not self._local_model:
            try:
                asyncio.create_task(self._router.close_local_model())
            except RuntimeError:
                pass
        return error

    def _save_spinner_speed(self, level: int) -> str | None:
        self._spinner_speed = level
        spinner = self.query_one("#activity-spinner", ActivitySpinner)
        spinner.set_speed_level(level)
        error = save_spinner_speed(level)
        spinner.preview_once()
        return error

    def _save_orb_animation(self, mode: str) -> str | None:
        mode = normalize_orb_mode(mode)
        self._orb_animation = mode
        try:
            self.query_one("#orb", Orb).set_mode(mode)
        except NoMatches:
            pass
        return save_orb_animation(mode)

    def _save_orb_duration(self, seconds: float) -> str | None:
        self._orb_duration = normalize_orb_duration(seconds)
        return save_orb_duration(self._orb_duration)

    def _preview_spinner_speed(self, level: int) -> None:
        spinner = self.query_one("#activity-spinner", ActivitySpinner)
        spinner.set_speed_level(level)
        spinner.preview_once()

    def _restore_spinner_speed(self, level: int) -> None:
        spinner = self.query_one("#activity-spinner", ActivitySpinner)
        spinner.set_speed_level(level)

    def _orb_preview_rows(self) -> int:
        mode = self._slash.orb_preview_mode
        if mode is None:
            return 0
        height = self.size.height or self.app.size.height or 20
        # Keep the menu preview line plus at least two list rows.
        reserved = 6 if self._is_home else 8
        available = height - reserved - 2
        if available <= 0:
            return 0
        _scale, _cols, target_rows = self._orb_geometry_for_screen(mode)
        return max(1, min(target_rows, available))

    def _slash_max_list_rows(self) -> int:
        height = self.size.height or self.app.size.height or 20
        # Keep the 3-row input bar, 2-row key hints, and 1-row preview.
        # On the output screen the log keeps at least one visible row.
        reserved = 6 if self._is_home else 8
        preview_rows = self._orb_preview_rows()
        return max(1, min(14, height - reserved - preview_rows))

    def _messenger_max_list_rows(self) -> int:
        return self._slash_max_list_rows()

    def _sync_messenger_menu(self) -> None:
        menu = self.query_one("#messenger-menu", MessengerMenu)
        if not self._messenger.active:
            menu.hide()
            self.remove_class("messenger-open")
            return
        if (
            self._is_home
            and not self.has_class("messenger-open")
            and not self.has_class("slash-open")
        ):
            self._remember_home_center()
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
        if (
            self._is_home
            and not self.has_class("slash-open")
            and not self.has_class("messenger-open")
        ):
            self._remember_home_center()
        self.add_class("slash-open")
        menu.update_view(
            self._slash.rows,
            self._slash.highlighted,
            self._slash.preview_text,
            self._slash_max_list_rows(),
            self._slash.orb_preview_mode,
            self._orb_preview_rows(),
            self._orb_duration if self._slash.node == "orb-duration" else None,
            self._save_orb_duration if self._slash.node == "orb-duration" else None,
        )

    def _sync_slash_menu_highlight(self) -> None:
        """Update only the highlighted row and preview; no list rebuild."""
        menu = self.query_one("#slash-menu", SlashMenu)
        menu.update_highlight(
            self._slash.highlighted,
            self._slash.preview_text,
            self._slash.orb_preview_mode,
            self._orb_preview_rows(),
            self._orb_duration if self._slash.node == "orb-duration" else None,
            self._save_orb_duration if self._slash.node == "orb-duration" else None,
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

    def slash_menu_left(self) -> bool:
        """Move the orb duration slider to the previous stop when active."""
        if not self._slash.active or self._slash.node != "orb-duration":
            return False
        try:
            slider = self.query_one("#slash-menu-orb-duration-slider", OrbDurationSlider)
        except NoMatches:
            return False
        slider.move_previous()
        self._sync_slash_menu_highlight()
        return True

    def slash_menu_right(self) -> bool:
        """Move the orb duration slider to the next stop when active."""
        if not self._slash.active or self._slash.node != "orb-duration":
            return False
        try:
            slider = self.query_one("#slash-menu-orb-duration-slider", OrbDurationSlider)
        except NoMatches:
            return False
        slider.move_next()
        self._sync_slash_menu_highlight()
        return True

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
                load_seconds = self._router.last_model_load_seconds
                request_seconds = self._router.last_model_request_seconds
                if load_seconds is not None:
                    output.write_line(f"Model load: {load_seconds:.2f}s")
                if request_seconds is not None:
                    output.write_line(
                        f"Model request: {request_seconds:.2f}s"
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
            # Finish the orb and clock synchronously so the main screen is
            # already settled when the new screen becomes app.screen.
            self._stop_slide()
            self._stop_clock()
            self._stop_orb_task(snap=True)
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
            self._begin_leaving_home(raw)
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
