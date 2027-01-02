"""Reusable Textual widgets for Jarvis-FOSS."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from datetime import datetime
from time import monotonic

from rich.cells import cell_len
from rich.color import Color
from rich.measure import measure_renderables
from rich.segment import Segment
from rich.style import Style
from rich.text import Text

from textual.geometry import Offset, Region
from textual.strip import Strip
from textual.timer import Timer
from textual.widgets import Label, RichLog, Static

from jarvis_foss.platforms.ansi import SgrState, sgr_runs
from jarvis_foss.tui.orb import (
    DEFAULT_ORB_MODE,
    ORB_MODES,
    fit_orb_canvas,
    normalize_orb_mode,
    orb_palette,
    orb_preferred_scale,
    render_orb_grid,
)
from jarvis_foss.tui.settings import (
    DEFAULT_SPINNER_SPEED,
    MAX_SPINNER_SPEED,
    MIN_SPINNER_SPEED,
    SPINNER_SPEED_SECONDS,
    normalize_spinner_speed,
    spinner_cycle_seconds,
)
from jarvis_foss.tui.theme import PALETTE

#: The spinner head glyph and the fade of the five trail cells behind it.
SPINNER_HEAD_CELL = "■"
SPINNER_OPACITIES = (1.0, 0.8, 0.6, 0.45, 0.3, 0.2)
SPINNER_BODY_WIDTH = len(SPINNER_OPACITIES)  # head + 5 trail cells

#: Level 10 (the original speed): one full cycle lasts about 1.6s.
#: Every level uses the same frame interval, so cycle time is independent
#: of the terminal width.
SPINNER_CYCLE_SECONDS = SPINNER_SPEED_SECONDS[10]
SPINNER_STEP_INTERVAL = 0.03
SPINNER_CYCLE_FRAMES = max(
    1, round(SPINNER_CYCLE_SECONDS / SPINNER_STEP_INTERVAL)
)
#: Minimum interval between spinner repaints during ordinary commands.
SPINNER_REFRESH_INTERVAL = 0.08
#: While the local model thinks, keep both orb and spinner repaints at
#: <=8 fps so animation does not starve the model on a phone CPU.
MODEL_THINKING_FRAME_INTERVAL = 0.13
ORB_THINKING_FRAME_INTERVAL = MODEL_THINKING_FRAME_INTERVAL


def spinner_cycle_frames_for_level(
    level: int, step_interval: float = SPINNER_STEP_INTERVAL
) -> int:
    """Return the number of animation frames for a spinner speed level."""
    seconds = spinner_cycle_seconds(level)
    return max(1, round(seconds / max(step_interval, 0.0001)))


def _resolve_cycle_frames(cycle_frames: int | None) -> int:
    if cycle_frames is None:
        return SPINNER_CYCLE_FRAMES
    return max(1, cycle_frames)


@dataclass(frozen=True)
class SpinnerState:
    """Pure animation state for the activity spinner.

    ``enter`` slides the body out from behind the left accent border,
    ``cycle`` bounces it between the left and right edges, and ``exit``
    slides it back behind the left border.
    """

    phase: str = "hidden"
    head: int = -1
    cycle_tick: int = 0
    completed_cycles: int = 0


def spinner_left_head(width: int) -> int:
    """Head column where the full body sits flush with the left edge."""
    if width <= 0:
        return -1
    return min(SPINNER_BODY_WIDTH - 1, width - 1)


def spinner_cycle_head(
    tick: int, width: int, cycle_frames: int | None = None
) -> int:
    """Head column for a cycle tick (left -> right -> left)."""
    if width <= 0:
        return -1
    left = spinner_left_head(width)
    right = width - 1
    if right <= left:
        return left
    frames = _resolve_cycle_frames(cycle_frames)
    frame = tick % frames
    progress = frame / max(1, frames - 1)
    if progress <= 0.5:
        distance = progress * 2.0
    else:
        distance = (1.0 - progress) * 2.0
    return left + int(round(distance * (right - left)))


def start_spinner_state(width: int) -> SpinnerState:
    """Return the initial entry state for the spinner."""
    return SpinnerState(
        phase="enter",
        head=0 if width > 0 else -1,
        cycle_tick=0,
        completed_cycles=0,
    )


def advance_spinner(
    state: SpinnerState,
    width: int,
    running_count: int,
    cycle_frames: int | None = None,
) -> SpinnerState:
    """Advance the spinner state by one frame without any real-time I/O."""
    if state.phase == "hidden" or width <= 0:
        return state
    frames = _resolve_cycle_frames(cycle_frames)
    left = spinner_left_head(width)

    if state.phase == "enter":
        if state.head < left:
            head = state.head + 1
            if head >= left:
                return SpinnerState(
                    phase="cycle",
                    head=left,
                    cycle_tick=0,
                    completed_cycles=state.completed_cycles,
                )
            return replace(state, head=head)
        return SpinnerState(
            phase="cycle",
            head=left,
            cycle_tick=0,
            completed_cycles=state.completed_cycles,
        )

    if state.phase == "cycle":
        tick = state.cycle_tick + 1
        if tick >= frames:
            completed = state.completed_cycles + 1
            if running_count <= 0 and completed >= 1:
                return SpinnerState(
                    phase="exit",
                    head=left,
                    cycle_tick=0,
                    completed_cycles=completed,
                )
            return SpinnerState(
                phase="cycle",
                head=left,
                cycle_tick=0,
                completed_cycles=completed,
            )
        return SpinnerState(
            phase="cycle",
            head=spinner_cycle_head(tick, width, frames),
            cycle_tick=tick,
            completed_cycles=state.completed_cycles,
        )

    if state.phase == "exit":
        if running_count > 0:
            # A new command arrived while leaving: re-enter from here
            # instead of restarting, so no visible jump.
            return SpinnerState(
                phase="enter",
                head=max(0, min(state.head, left)),
                cycle_tick=0,
                completed_cycles=state.completed_cycles,
            )
        head = state.head - 1
        # Keep the trail visible after the head crosses the left border.
        if head + SPINNER_BODY_WIDTH - 1 < 0:
            return SpinnerState(
                phase="hidden",
                head=-1,
                cycle_tick=0,
                completed_cycles=state.completed_cycles,
            )
        return replace(state, head=head)

    return SpinnerState()


def spinner_cells(
    head: int, width: int, direction: int = 1
) -> tuple[tuple[int, float], ...]:
    """Return visible ``(column, opacity)`` cells with the head leading.

    ``direction`` is +1 while moving right (trail to the left of the head)
    and -1 while moving left (trail to the right of the head). If cells
    overlap, the brighter opacity wins.
    """
    if width <= 0:
        return ()
    if direction == 0:
        direction = 1
    cells: dict[int, float] = {}
    for offset, opacity in enumerate(SPINNER_OPACITIES):
        column = head - direction * offset
        if 0 <= column < width:
            if opacity > cells.get(column, -1.0):
                cells[column] = opacity
    return tuple(sorted(cells.items()))


def spinner_frame(
    state: SpinnerState,
    width: int,
    cycle_frames: int | None = None,
) -> tuple[tuple[int, float], ...]:
    """Pure frame logic: map spinner state + width to visible cells."""
    if state.phase == "hidden" or width <= 0:
        return ()
    frames = _resolve_cycle_frames(cycle_frames)
    if state.phase == "cycle":
        head = spinner_cycle_head(state.cycle_tick, width, frames)
        direction = 1 if state.cycle_tick <= frames // 2 else -1
    elif state.phase == "enter":
        head = state.head
        direction = 1
    elif state.phase == "exit":
        head = state.head
        direction = -1
    else:
        return ()
    return spinner_cells(head, width, direction)


def _hex_to_rgb(color: str) -> tuple[int, int, int]:
    value = color.lstrip("#")
    return (
        int(value[0:2], 16),
        int(value[2:4], 16),
        int(value[4:6], 16),
    )


def _blend(color: str, background: str, opacity: float) -> str:
    """Blend ``color`` towards ``background`` at the given opacity."""
    fr, fg, fb = _hex_to_rgb(color)
    br, bg, bb = _hex_to_rgb(background)
    opacity = max(0.0, min(1.0, opacity))
    red = round(fr * opacity + br * (1.0 - opacity))
    green = round(fg * opacity + bg * (1.0 - opacity))
    blue = round(fb * opacity + bb * (1.0 - opacity))
    return f"#{red:02x}{green:02x}{blue:02x}"


def build_spinner_text(
    cells: tuple[tuple[int, float], ...], width: int
) -> Text:
    """Build a one-row Rich Text rendering of spinner cells."""
    text = Text(no_wrap=True, overflow="crop")
    if width <= 0:
        return text
    position = 0
    for column, opacity in cells:
        if column < 0 or column >= width:
            continue
        if column > position:
            text.append(" " * (column - position))
        color = _blend(PALETTE["cyan"], PALETTE["panel"], opacity)
        text.append(SPINNER_HEAD_CELL, style=color)
        position = column + 1
    if position < width:
        text.append(" " * (width - position))
    return text


#: Number of offset animation steps; including the starting position, the
#: slide exposes at least nine distinct positions on a normal screen.
OFFSET_SLIDE_STEPS = 8


class _ThrottledOffsetAnimation:
    """Offset animation that advances once per painted frame.

    Each step is a different offset value.  Time controls when the next
    step is due, but a step never advances until the previous one has
    actually been painted by the screen.  On slow Termux redraws this keeps
    every intermediate position visible instead of skipping straight from
    the old offset to the new one based only on elapsed time.
    """

    def __init__(
        self,
        widget,
        start_value: Offset,
        end_value: Offset,
        start_time: float,
        duration: float,
        easing,
        on_complete,
        level: str,
    ) -> None:
        self.widget = widget
        self.start_value = start_value
        self.end_value = end_value
        self.final_value = end_value
        self.start_time = start_time
        self.duration = max(0.001, float(duration))
        self.easing = easing
        self.on_complete = on_complete
        self.level = level
        self._last_value = start_value
        self._positions = [start_value]
        for step in range(1, OFFSET_SLIDE_STEPS):
            value = start_value.blend(
                end_value, easing(step / OFFSET_SLIDE_STEPS)
            )
            if value != self._positions[-1]:
                self._positions.append(value)
        if self._positions[-1] != end_value:
            self._positions.append(end_value)
        self._index = 0
        self._last_paint_epoch = self._paint_epoch()

    def _paint_epoch(self) -> int | None:
        try:
            screen = self.widget.screen
        except Exception:
            return None
        return getattr(screen, "_paint_epoch", None)

    def __call__(self, time: float, app_animation_level: str = "full") -> bool:
        if app_animation_level == "none" or (
            app_animation_level == "basic" and self.level == "full"
        ):
            if self._last_value != self.end_value:
                self._last_value = self.end_value
                self.widget.offset = self.end_value
            return True
        last_index = len(self._positions) - 1
        if self._index >= last_index:
            if self._last_value != self.end_value:
                self._last_value = self.end_value
                self.widget.offset = self.end_value
            return True
        epoch = self._paint_epoch()
        if (
            epoch is not None
            and self._last_paint_epoch is not None
            and epoch <= self._last_paint_epoch
        ):
            return False
        next_index = self._index + 1
        target_time = (
            self.start_time
            + self.duration * next_index / max(1, last_index)
        )
        if time < target_time:
            return False
        if epoch is not None:
            self._last_paint_epoch = epoch
        self._index = next_index
        value = self._positions[next_index]
        if value != self._last_value:
            self._last_value = value
            self.widget.offset = value
        if next_index >= last_index:
            if self._last_value != self.end_value:
                self._last_value = self.end_value
                self.widget.offset = self.end_value
            return True
        return False

    async def stop(self, complete: bool = True) -> None:
        if complete and self._last_value != self.end_value:
            self._last_value = self.end_value
            self.widget.offset = self.end_value
        if self.on_complete is not None:
            result = self.on_complete()
            if hasattr(result, "__await__"):
                await result


class ThrottledOffsetMixin:
    """Animate offsets without triggering 60 layout refreshes per second."""

    def __textual_animation__(
        self,
        attribute: str,
        start_value: object,
        value: object,
        start_time: float,
        *,
        duration: float | None,
        speed: float | None,
        easing,
        on_complete=None,
        level: str = "full",
    ):
        if attribute != "offset":
            return None
        if not isinstance(start_value, Offset) or not isinstance(value, Offset):
            return None
        if duration is None:
            assert speed is not None
            duration = start_value.get_distance_to(value) / max(speed, 1e-6)
        scheduled_complete = None
        if on_complete is not None:
            def scheduled_complete(callback=on_complete):
                self.app.call_later(callback)
        return _ThrottledOffsetAnimation(
            self,
            start_value,
            value,
            start_time,
            duration,
            easing,
            scheduled_complete,
            level,
        )


class ActivitySpinner(Static):
    """Animated activity indicator rendered in the input bar's third row."""

    STEP_INTERVAL = SPINNER_STEP_INTERVAL

    def __init__(
        self, speed_level: int = DEFAULT_SPINNER_SPEED, **kwargs
    ) -> None:
        kwargs.setdefault("markup", False)
        super().__init__("", **kwargs)
        self._state = SpinnerState()
        self._running_count = 0
        self._pending_start = False
        self._ready = True
        self._animating = False
        self._animation_timer: Timer | None = None
        self._last_refresh = 0.0
        self._preview_requested = False
        self._thinking = False
        self._speed_level = DEFAULT_SPINNER_SPEED
        self._cycle_seconds = spinner_cycle_seconds(DEFAULT_SPINNER_SPEED)
        self._cycle_frames = SPINNER_CYCLE_FRAMES
        self._step_interval = SPINNER_STEP_INTERVAL
        self.set_speed_level(speed_level)
        self.display = False

    @property
    def running_count(self) -> int:
        return self._running_count

    @property
    def is_animating(self) -> bool:
        return self._animating

    @property
    def speed_level(self) -> int:
        return self._speed_level

    @property
    def cycle_seconds(self) -> float:
        return self._cycle_seconds

    @property
    def cycle_frames(self) -> int:
        return self._cycle_frames

    @property
    def step_interval(self) -> float:
        return self._step_interval

    @property
    def is_thinking(self) -> bool:
        return self._thinking

    @property
    def refresh_interval(self) -> float:
        if self._thinking:
            return MODEL_THINKING_FRAME_INTERVAL
        return SPINNER_REFRESH_INTERVAL

    def set_thinking(self, thinking: bool) -> None:
        """Slow spinner repaints while the local model is thinking."""
        self._thinking = bool(thinking)
        if not self._thinking and self._animating:
            self._refresh_frame()

    def set_speed_level(self, level: int) -> None:
        """Apply a speed level immediately (also affects a live spinner)."""
        level = normalize_spinner_speed(level)
        self._speed_level = level
        self._cycle_seconds = spinner_cycle_seconds(level)
        self._cycle_frames = spinner_cycle_frames_for_level(
            level, self.STEP_INTERVAL
        )
        # Spread the selected cycle time evenly over the frames so every
        # level lasts exactly its configured number of seconds.
        self._step_interval = self._cycle_seconds / self._cycle_frames
        if self._animating:
            if self._animation_timer is not None:
                self._animation_timer.stop()
                self._animation_timer = self.set_interval(
                    self._step_interval, self._tick
                )
            self._refresh_frame()

    def preview_once(self) -> None:
        """Run the spinner through one preview cycle, then hide it."""
        if not self._ready:
            self._preview_requested = True
            return
        if not self._animating:
            self._start()

    def set_ready(self, ready: bool) -> None:
        """Allow/disallow starting while the input bar is still sliding."""
        self._ready = ready
        if not ready:
            return
        if self._preview_requested:
            self._preview_requested = False
            if not self._animating:
                self._start()
        elif (
            not self._animating
            and (self._running_count > 0 or self._pending_start)
        ):
            self._start()

    def add_command(self) -> None:
        """Mark another backend command as active."""
        self._running_count += 1
        if not self._animating:
            if self._ready:
                self._start()
            else:
                # Remember fast commands that finish before the slide does,
                # so they still get one full spinner cycle afterwards.
                self._pending_start = True

    def remove_command(self) -> None:
        """Mark one backend command as finished."""
        if self._running_count > 0:
            self._running_count -= 1

    def reset(self) -> None:
        """Hide at once, stop the timer, and forget running commands."""
        self._running_count = 0
        self._pending_start = False
        self._ready = True
        self._preview_requested = False
        self._stop_and_hide()

    def _render_width(self) -> int:
        width = self.size.width
        if width <= 0:
            width = self.content_region.width
        if width <= 0 and self.parent is not None:
            width = self.parent.content_region.width
        return max(0, width)

    def _current_head(self) -> int:
        if self._state.phase == "hidden":
            return -1
        if self._state.phase == "cycle":
            return spinner_cycle_head(
                self._state.cycle_tick,
                self._render_width(),
                self._cycle_frames,
            )
        return self._state.head

    def render(self) -> Text:
        width = self._render_width()
        return build_spinner_text(
            spinner_frame(self._state, width, self._cycle_frames), width
        )

    def _refresh_frame(self, force: bool = False) -> None:
        now = monotonic()
        # Keep the logical cycle at the configured step interval while
        # coalescing screen repaints. Each repaint re-renders the whole
        # compositor screen on Textual, which is costly on a phone.
        if not force and now - self._last_refresh < self.refresh_interval:
            return
        self._last_refresh = now
        self.refresh()

    def _start(self) -> None:
        width = self._render_width()
        self._pending_start = False
        self._state = start_spinner_state(width)
        self._animating = True
        self.display = True
        self._refresh_frame(force=True)
        if self._animation_timer is not None:
            self._animation_timer.stop()
        self._animation_timer = self.set_interval(
            self._step_interval, self._tick
        )

    def _stop_and_hide(self) -> None:
        if self._animation_timer is not None:
            self._animation_timer.stop()
            self._animation_timer = None
        self._animating = False
        self._pending_start = False
        self._state = SpinnerState()
        self.display = False

    def _tick(self) -> None:
        if not self._animating:
            return
        width = self._render_width()
        next_state = advance_spinner(
            self._state,
            width,
            self._running_count,
            self._cycle_frames,
        )
        if next_state.phase == "hidden":
            self._stop_and_hide()
            return
        self._state = next_state
        self._refresh_frame()

    def on_resize(self, event: object = None) -> None:
        if self._animating:
            self._refresh_frame(force=True)

    def on_unmount(self) -> None:
        self._stop_and_hide()


def _rich_color(spec: int | tuple[int, int, int]) -> Color:
    if isinstance(spec, tuple):
        return Color.from_rgb(*spec)
    return Color.from_ansi(spec)


def _sgr_style(state: SgrState) -> Style | None:
    if state.is_default():
        return None
    kwargs: dict[str, object] = {}
    if state.fg is not None:
        kwargs["color"] = _rich_color(state.fg)
    if state.bg is not None:
        kwargs["bgcolor"] = _rich_color(state.bg)
    if state.bold:
        kwargs["bold"] = True
    if state.dim:
        kwargs["dim"] = True
    if state.italic:
        kwargs["italic"] = True
    if state.underline:
        kwargs["underline"] = True
    if state.blink:
        kwargs["blink"] = True
    if state.reverse:
        kwargs["reverse"] = True
    if state.conceal:
        kwargs["conceal"] = True
    if state.strike:
        kwargs["strike"] = True
    return Style(**kwargs)


def sgr_to_rich_text(
    text: str,
    state: SgrState | None = None,
    base_style: str | None = None,
) -> tuple[Text, SgrState]:
    """Render SGR escape codes as Rich text spans (never Rich markup)."""
    runs, final_state = sgr_runs(text, state)
    base: Style | None = None
    base_checked = False
    rich_text = Text()
    for chunk, sgr_state in runs:
        span_style = _sgr_style(sgr_state)
        if base_style is not None:
            if span_style is None:
                span_style = base_style  # type: ignore[assignment]
            else:
                if not base_checked:
                    base_checked = True
                    try:
                        base = Style.parse(base_style)
                    except Exception:
                        base = None
                if base is not None:
                    span_style = base + span_style
        rich_text.append(chunk, style=span_style)
    return rich_text, final_state


class OutputLog(RichLog):
    """Scrollable command output log.

    Uses Rich Text, wraps long lines to fit narrow screens, renders ANSI SGR
    colours/styles, and never interprets user input as Textual/Rich markup.
    """

    def __init__(self, *args, wrap: bool = True, **kwargs) -> None:
        super().__init__(*args, wrap=wrap, min_width=1, **kwargs)
        self._sgr_state = SgrState()

    def reset_ansi(self) -> None:
        """Forget any SGR style left active by a previous command."""
        self._sgr_state = SgrState()

    def _fallback_width(self) -> int | None:
        """Return the real content width when the layout has no size yet.

        ``/#output`` is ``display:none`` on the home screen.  After a
        ``/clear`` the widget's RichLog size is already known, so an echo
        written before the re-show layout runs would otherwise render at
        width 0 (and, with ``min_width=1``, wrap one character per line).
        """
        width = self.scrollable_content_region.width
        if width > 1 and self.display:
            return None
        try:
            screen = self.screen
            width = screen.content_region.width - self.styles.gutter.width
        except Exception:
            try:
                width = self.app.size.width - 2
            except Exception:
                return None
        return max(2, int(width))

    def write(
        self,
        content,
        width: int | None = None,
        expand: bool = False,
        shrink: bool = True,
        scroll_end: bool | None = None,
        animate: bool = False,
    ):
        available: int | None = None
        if width is None and getattr(self, "_size_known", True):
            available = self._fallback_width()
        if available is not None:
            renderable = self._make_renderable(content)
            console = self.app.console
            render_options = console.options
            if isinstance(renderable, Text) and not self.wrap:
                render_options = render_options.update(
                    overflow="ignore", no_wrap=True
                )
            natural = measure_renderables(
                console, render_options, [renderable]
            ).maximum
            render_width = natural
            if expand:
                render_width = max(render_width, available)
            if shrink and natural > available:
                render_width = min(natural, available)
            render_width = max(render_width, self.min_width)
            return super().write(
                content,
                width=render_width,
                scroll_end=scroll_end,
                animate=animate,
            )
        return super().write(
            content,
            width=width,
            expand=expand,
            shrink=shrink,
            scroll_end=scroll_end,
            animate=animate,
        )

    def write_line(
        self, text: str, style: str | None = None, ansi: bool = True
    ) -> None:
        if ansi:
            rich_text, self._sgr_state = sgr_to_rich_text(
                text, self._sgr_state, style
            )
        else:
            rich_text = Text(text)
            if style is not None:
                rich_text.stylize(style)
        self.write(rich_text)


class KeyHints(ThrottledOffsetMixin, Label):
    """Bottom key hint strip."""

    def __init__(self, **kwargs) -> None:
        super().__init__("^Q Quit  |  Enter Run", **kwargs)


# ---------------------------------------------------------------------------
# Fixed top status bar
# ---------------------------------------------------------------------------

STATUS_TITLE = "JARVIS-FOSS"
STATUS_BAR_HEIGHT = 1
STATUS_CLOCK_WIDTH = 5


def format_clock(now: datetime | None = None) -> str:
    """Return the status-bar clock as ``HH.MM`` (local time)."""
    return (now or datetime.now()).strftime("%H.%M")


def build_status_bar_text(
    width: int,
    *,
    clock: str,
    reveal: str = "full",
) -> Text:
    """Build the one-row status bar text at exactly ``width`` cells.

    The clock is always visible; the wordmark only appears whole when
    ``reveal == "full"``.
    """
    width = max(0, int(width))
    text = Text(no_wrap=True, overflow="crop")
    if width <= 0:
        return text
    chars = [" "] * width
    styles: list[str | None] = [None] * width

    def put(col: int, value: str, style: str | None) -> None:
        for offset, char in enumerate(value):
            x = col + offset
            if 0 <= x < width:
                chars[x] = char
                styles[x] = style

    put(0, clock, PALETTE["text"])

    if reveal == "full":
        start_col = max(0, (width - len(STATUS_TITLE)) // 2)
        for offset, char in enumerate(STATUS_TITLE):
            if offset < 6:
                style = PALETTE["accent"]
            elif offset == 6:
                style = PALETTE["muted"]
            else:
                style = PALETTE["cyan"]
            put(start_col + offset, char, style)

    col = 0
    while col < width:
        style = styles[col]
        end = col + 1
        while end < width and styles[end] == style:
            end += 1
        text.append("".join(chars[col:end]), style=style)
        col = end
    return text


class StatusBar(Static):
    """Fixed one-row status panel: clock, centred wordmark."""

    def __init__(self, **kwargs) -> None:
        kwargs.setdefault("markup", False)
        super().__init__("", **kwargs)
        self._clock = format_clock()
        self._reveal = "hidden"

    @property
    def reveal(self) -> str:
        return self._reveal

    @property
    def clock_text(self) -> str:
        return self._clock

    def set_clock(self, text: str) -> None:
        self._clock = text
        self.refresh()

    def set_reveal(self, reveal: str) -> None:
        self._reveal = "full" if reveal == "full" else "hidden"
        self.refresh()

    def reset(self) -> None:
        self._clock = format_clock()
        self._reveal = "hidden"
        self.refresh()

    def _render_width(self) -> int:
        width = self.content_region.width
        if width <= 0 and self.size.width > 0:
            width = max(0, self.size.width - 1)
        if width <= 0:
            try:
                width = max(0, self.app.size.width - 3)
            except Exception:
                width = 0
        return width

    def render(self) -> Text:
        return build_status_bar_text(
            self._render_width(),
            clock=self._clock,
            reveal=self._reveal,
        )


# ---------------------------------------------------------------------------
# Half-block orby orb (drawing maths lives in tui/orb.py)
# ---------------------------------------------------------------------------

#: At most 20 frames per second, and only while the orb is visible.
ORB_FRAME_INTERVAL = 0.1


def _orb_rich_text(
    grid: list[list[tuple[str, tuple[int, int, int], tuple[int, int, int]]]],
    background: tuple[int, int, int],
) -> Text:
    """Convert a pure orb pixel grid into styled 24-bit Rich Text.

    Cells that are fully transparent keep no background style so the orb
    widget never paints an opaque rectangle over the status bar or output.
    """
    text = Text(no_wrap=True, overflow="crop")
    styles: dict[tuple, Style] = {}

    def style_for(fg: tuple[int, int, int], bc: tuple[int, int, int]) -> Style:
        key = (fg, bc)
        style = styles.get(key)
        if style is None:
            if bc == background:
                style = Style(color=Color.from_rgb(*fg))
            else:
                style = Style(
                    color=Color.from_rgb(*fg),
                    bgcolor=Color.from_rgb(*bc),
                )
            styles[key] = style
        return style

    for row_index, row in enumerate(grid):
        if row_index:
            text.append("\n")
        col = 0
        length = len(row)
        while col < length:
            _char, fg, bc = row[col]
            if fg == background and bc == background:
                end = col + 1
                while end < length:
                    _c, nfg, nbc = row[end]
                    if nfg != background or nbc != background:
                        break
                    end += 1
                text.append(" " * (end - col))
                col = end
                continue
            if fg == background:
                # Only the lower half pixel is lit.
                key = ("lower", bc)
                style = styles.get(key)
                if style is None:
                    style = Style(color=Color.from_rgb(*bc))
                    styles[key] = style
                end = col + 1
                while end < length and row[end][1] == background and row[end][2] == bc:
                    end += 1
                text.append("▄" * (end - col), style=style)
                col = end
                continue
            if bc == background:
                key = ("upper", fg)
                style = styles.get(key)
                if style is None:
                    style = Style(color=Color.from_rgb(*fg))
                    styles[key] = style
                end = col + 1
                while end < length and row[end][1] == fg and row[end][2] == background:
                    end += 1
                text.append("▀" * (end - col), style=style)
                col = end
                continue
            style = style_for(fg, bc)
            end = col + 1
            while end < length and row[end][1] == fg and row[end][2] == bc:
                end += 1
            text.append("▀" * (end - col), style=style)
            col = end
    return text

#: A single drawable cell: ``(char, fg_rgb, lower_rgb_or_None)``.
#: ``lower_rgb`` is None when the lower half-cell must stay transparent.
DrawCell = tuple[str, tuple[int, int, int], tuple[int, int, int] | None]


def _orb_grid_to_draw_grid(
    grid: list[list[tuple[str, tuple[int, int, int], tuple[int, int, int]]]],
    background: tuple[int, int, int],
) -> list[list[DrawCell | None]]:
    """Turn a pure orb grid into transparent-aware draw cells."""
    rows: list[list[DrawCell | None]] = []
    for row in grid:
        draw_row: list[DrawCell | None] = []
        for _char, fg, bc in row:
            upper_lit = fg != background
            lower_lit = bc != background
            if not upper_lit and not lower_lit:
                draw_row.append(None)
            elif upper_lit and not lower_lit:
                # Upper half lit: draw the upper block over the real lower half.
                draw_row.append(("▀", fg, None))
            elif lower_lit and not upper_lit:
                # Lower half lit: draw the lower block under the real upper half.
                draw_row.append(("▄", bc, None))
            else:
                draw_row.append(("▀", fg, bc))
        rows.append(draw_row)
    return rows


def _draw_grid_to_text(grid: list[list[DrawCell | None]]) -> Text:
    """Render draw cells as a Rich Text block of the full canvas size."""
    text = Text(no_wrap=True, overflow="crop")
    for row_index, row in enumerate(grid):
        if row_index:
            text.append("\n")
        col = 0
        while col < len(row):
            cell = row[col]
            if cell is None:
                end = col + 1
                while end < len(row) and row[end] is None:
                    end += 1
                text.append(" " * (end - col))
                col = end
                continue
            char, fg, lower = cell
            if lower is None:
                style = Style(color=Color.from_rgb(*fg))
            else:
                style = Style(
                    color=Color.from_rgb(*fg),
                    bgcolor=Color.from_rgb(*lower),
                )
            text.append(char, style=style)
            col += 1
    return text


def _strip_to_cells(
    strip: Strip, width: int, fallback_style: Style
) -> list[tuple[str | None, Style]]:
    """Expand a Strip into one ``(char, style)`` entry per terminal cell."""
    cells: list[tuple[str | None, Style]] = []
    for text, style, control in strip:
        if control:
            continue
        segment_style = style if style is not None else fallback_style
        for char in text:
            if len(cells) >= width:
                break
            char_width = cell_len(char)
            if char_width == 0:
                if cells and cells[-1][0] is not None:
                    cells[-1] = (cells[-1][0] + char, cells[-1][1])
                continue
            if char_width == 2:
                cells.append((char, segment_style))
                if len(cells) < width:
                    cells.append((None, segment_style))
            else:
                cells.append((char, segment_style))
        if len(cells) >= width:
            break
    while len(cells) < width:
        cells.append((" ", fallback_style))
    return cells


@dataclass
class _ShrinkState:
    """Banner-to-orb shrink geometry and current progress."""

    banner: list[list[DrawCell | None]]
    banner_left: float
    banner_top: float
    center_x: float
    center_y: float
    canvas_cols: int
    canvas_rows: int
    orb_cols: int
    orb_rows: int
    orb_left: int
    orb_top: int
    orb_draw: list[list[DrawCell | None]]
    progress: float = 0.0


class Orb(Static):
    """Animated half-block orb for the home-to-status-bar transition."""

    def __init__(self, mode: str = DEFAULT_ORB_MODE, **kwargs) -> None:
        kwargs.setdefault("markup", False)
        super().__init__("", **kwargs)
        self._mode = normalize_orb_mode(mode)
        self._time = 0.0
        self._pixel_scale = 1.0
        self._canvas_cols = 24
        self._canvas_rows = 12
        self._palette = orb_palette(PALETTE["surface"])
        self._animation_timer: Timer | None = None
        self._frame_interval = ORB_FRAME_INTERVAL
        self._last_tick = monotonic()
        self._shrink: _ShrinkState | None = None
        self._underlay_cache: dict[tuple, list] = {}
        self._draw_grid_cache_key: tuple | None = None
        self._draw_grid_cache: list[list[DrawCell | None]] | None = None
        self._grid_epoch = 0
        self._lines_cache: dict[tuple, list[Strip]] = {}
        self.display = False

    @property
    def mode(self) -> str:
        return self._mode

    @property
    def time(self) -> float:
        return self._time

    @property
    def pixel_scale(self) -> float:
        return self._pixel_scale

    @property
    def canvas_size(self) -> tuple[int, int]:
        return self._canvas_cols, self._canvas_rows

    @property
    def is_animating(self) -> bool:
        return self._animation_timer is not None

    @property
    def is_shrinking(self) -> bool:
        return self._shrink is not None

    @property
    def frame_interval(self) -> float:
        return self._frame_interval

    def set_frame_interval(self, interval: float) -> None:
        """Change the animation frame interval, restarting the timer if live."""
        value = max(0.001, float(interval))
        if value == self._frame_interval:
            return
        self._frame_interval = value
        if self._animation_timer is not None:
            self._stop_timer()
            self._start_timer()

    def set_mode(self, mode: str) -> None:
        self._mode = normalize_orb_mode(mode)
        self.refresh()

    def set_pixel_scale(self, scale: float) -> None:
        self._pixel_scale = max(0.01, float(scale))
        self.refresh()

    def show(
        self,
        mode: str,
        pixel_scale: float,
        cols: int,
        rows: int,
    ) -> None:
        """Show the orb with a fresh clock and start drawing at <=20 fps."""
        self._mode = normalize_orb_mode(mode)
        self._shrink = None
        self._underlay_cache.clear()
        self._lines_cache.clear()
        self._time = 0.0
        self._pixel_scale = max(0.01, float(pixel_scale))
        self._canvas_cols = max(1, int(cols))
        self._canvas_rows = max(1, int(rows))
        self.styles.width = self._canvas_cols
        self.styles.height = self._canvas_rows
        self.display = True
        self._last_tick = monotonic()
        self._start_timer()
        self.refresh()

    def show_shrink(
        self,
        mode: str,
        pixel_scale: float,
        canvas_cols: int,
        canvas_rows: int,
        banner: list[list[DrawCell | None]],
        banner_offset: tuple[float, float],
        orb_cols: int,
        orb_rows: int,
        orb_offset: tuple[int, int],
        progress: float = 0.0,
    ) -> None:
        """Show the captured banner pixels before they collapse into the orb."""
        self._mode = normalize_orb_mode(mode)
        self._time = 0.0
        self._pixel_scale = max(0.01, float(pixel_scale))
        self._canvas_cols = max(1, int(canvas_cols))
        self._canvas_rows = max(1, int(canvas_rows))
        self._underlay_cache.clear()
        self._lines_cache.clear()
        self.styles.width = self._canvas_cols
        self.styles.height = self._canvas_rows
        orb_grid = render_orb_grid(
            self._mode,
            0.0,
            self._pixel_scale,
            max(1, int(orb_cols)),
            max(1, int(orb_rows)),
            self._palette,
        )
        orb_draw = _orb_grid_to_draw_grid(orb_grid, self._palette[0])
        banner_left, banner_top = banner_offset
        banner_width = len(banner[0]) if banner else 0
        self._shrink = _ShrinkState(
            banner=banner,
            banner_left=float(banner_left),
            banner_top=float(banner_top),
            center_x=float(banner_left) + banner_width / 2.0,
            center_y=float(banner_top) + len(banner) / 2.0,
            canvas_cols=self._canvas_cols,
            canvas_rows=self._canvas_rows,
            orb_cols=max(1, int(orb_cols)),
            orb_rows=max(1, int(orb_rows)),
            orb_left=int(orb_offset[0]),
            orb_top=int(orb_offset[1]),
            orb_draw=orb_draw,
            progress=max(0.0, min(1.0, float(progress))),
        )
        self.display = True
        self._last_tick = monotonic()
        # The screen drives the shrink frames; the animation frame timer
        # starts once the full orb begins playing.
        self._stop_timer()
        self.refresh()

    def set_shrink_progress(self, progress: float) -> None:
        if self._shrink is None:
            return
        self._shrink.progress = max(0.0, min(1.0, float(progress)))
        self.refresh()

    def hide(self) -> None:
        self._shrink = None
        self._underlay_cache.clear()
        self._lines_cache.clear()
        self.display = False
        self._stop_timer()

    def _start_timer(self) -> None:
        if self._animation_timer is None:
            self._animation_timer = self.set_interval(
                self._frame_interval, self._tick
            )

    def _stop_timer(self) -> None:
        if self._animation_timer is not None:
            self._animation_timer.stop()
            self._animation_timer = None

    def _tick(self) -> None:
        if not self.display:
            self._stop_timer()
            return
        now = monotonic()
        dt = max(0.0, min(0.15, now - self._last_tick))
        self._last_tick = now
        if self._shrink is not None:
            # The shrink sequence is driven frame-by-frame from the screen.
            return
        self._time += dt
        self.refresh()

    def on_unmount(self) -> None:
        self._stop_timer()

    def _orb_draw_grid(self) -> list[list[DrawCell | None]]:
        grid = render_orb_grid(
            self._mode,
            self._time,
            self._pixel_scale,
            self._canvas_cols,
            self._canvas_rows,
            self._palette,
        )
        return _orb_grid_to_draw_grid(grid, self._palette[0])

    @staticmethod
    def _sample_banner(
        banner: list[list[DrawCell | None]],
        tx: int,
        ty: int,
        target_w: int,
        target_h: int,
    ) -> DrawCell | None:
        if not banner or not banner[0]:
            return None
        source_h = len(banner)
        source_w = len(banner[0])
        x0 = (tx * source_w) // target_w
        x1 = max(x0 + 1, ((tx + 1) * source_w + target_w - 1) // target_w)
        y0 = (ty * source_h) // target_h
        y1 = max(y0 + 1, ((ty + 1) * source_h + target_h - 1) // target_h)
        for sy in range(y0, min(y1, source_h)):
            for sx in range(x0, min(x1, source_w)):
                cell = banner[sy][sx]
                if cell is not None:
                    return cell
        return None

    def _shrink_draw_grid(self) -> list[list[DrawCell | None]]:
        state = self._shrink
        assert state is not None
        cols, rows = state.canvas_cols, state.canvas_rows
        progress = state.progress
        if progress >= 1.0:
            grid: list[list[DrawCell | None]] = [
                [None for _ in range(cols)] for _ in range(rows)
            ]
            for oy, orb_row in enumerate(state.orb_draw):
                gy = state.orb_top + oy
                if not 0 <= gy < rows:
                    continue
                for ox, cell in enumerate(orb_row):
                    gx = state.orb_left + ox
                    if cell is not None and 0 <= gx < cols:
                        grid[gy][gx] = cell
            return grid

        grid = [[None for _ in range(cols)] for _ in range(rows)]
        banner = state.banner
        banner_w = len(banner[0]) if banner else 0
        banner_h = len(banner)

        # Stage 1: the real banner cells collapse towards their centre,
        # getting narrower and shorter (resampled, not replaced by a dot).
        if banner and progress < 0.9:
            if progress <= 0.55:
                factor = 1.0 - 0.78 * (
                    lambda x: x * x * (3.0 - 2.0 * x)
                )(progress / 0.55)
            else:
                q = (progress - 0.55) / 0.35
                factor = 0.22 * (1.0 - 0.55 * (q * q * (3.0 - 2.0 * q)))
            target_w = max(1, round(banner_w * factor))
            target_h = max(1, round(banner_h * factor))
            left = int(round(state.center_x - target_w / 2.0))
            top = int(round(state.center_y - target_h / 2.0))
            for ty in range(target_h):
                gy = top + ty
                if not 0 <= gy < rows:
                    continue
                for tx in range(target_w):
                    gx = left + tx
                    if not 0 <= gx < cols:
                        continue
                    cell = self._sample_banner(
                        banner, tx, ty, target_w, target_h
                    )
                    if cell is not None:
                        grid[gy][gx] = cell

        # Stage 2: the orb grows out from the collapsed banner core until
        # it is the exact first frame of the chosen orb animation.
        if progress > 0.45:
            q = max(0.0, min(1.0, (progress - 0.45) / 0.55))
            reveal = q * q * (3.0 - 2.0 * q)
            orb_cx = (state.orb_cols - 1) / 2.0
            orb_cy = (state.orb_rows - 1) / 2.0
            radii = []
            for oy, orb_row in enumerate(state.orb_draw):
                for ox, cell in enumerate(orb_row):
                    if cell is not None:
                        radii.append(
                            (ox, oy, cell, math.hypot(ox - orb_cx, oy - orb_cy))
                        )
            max_orb_radius = max(
                (radius for _ox, _oy, _cell, radius in radii),
                default=0.0,
            )
            threshold = reveal * (max_orb_radius + 1e-6)
            for ox, oy, cell, radius in radii:
                gy = state.orb_top + oy
                if not 0 <= gy < rows:
                    continue
                gx = state.orb_left + ox
                if not 0 <= gx < cols:
                    continue
                if radius <= threshold + 1e-9:
                    grid[gy][gx] = cell

        if not any(cell is not None for row in grid for cell in row):
            # Never allow an empty centre while shrinking.
            center_cell = None
            for row in state.orb_draw:
                for cell in row:
                    if cell is not None:
                        center_cell = cell
                        break
                if center_cell is not None:
                    break
            cy = min(max(0, rows // 2), rows - 1)
            cx = min(max(0, cols // 2), cols - 1)
            grid[cy][cx] = center_cell
        return grid

    def _current_draw_grid(self) -> list[list[DrawCell | None]]:
        shrink = self._shrink
        if shrink is not None:
            key: tuple = (
                "shrink",
                id(shrink),
                shrink.progress,
                self._canvas_cols,
                self._canvas_rows,
            )
        else:
            key = (
                "orb",
                self._mode,
                self._time,
                self._pixel_scale,
                self._canvas_cols,
                self._canvas_rows,
            )
        if key == self._draw_grid_cache_key and self._draw_grid_cache is not None:
            return self._draw_grid_cache
        if shrink is not None:
            grid = self._shrink_draw_grid()
        else:
            grid = self._orb_draw_grid()
        self._draw_grid_cache_key = key
        self._draw_grid_cache = grid
        self._grid_epoch += 1
        return grid

    def _underlay_cells(
        self,
        layers,
        screen_x: int,
        screen_y: int,
        width: int,
    ) -> list[tuple[str | None, Style]]:
        fallback_style = Style(bgcolor=Color.from_rgb(*self._palette[0]))
        cells: list[tuple[str | None, Style]] = [
            (" ", fallback_style) for _ in range(width)
        ]
        if width <= 0 or screen_y < 0 or screen_y >= len(layers):
            return cells
        row_layers = layers[screen_y]
        orb_index: int | None = None
        for index, (widget, _cropped, _region) in enumerate(row_layers):
            if widget is self:
                orb_index = index
                break
        if orb_index is None:
            return cells

        # row_layers is front-to-back.  Paint everything behind the orb
        # from back to front so the topmost underlying widget wins.
        for widget, cropped, region in reversed(row_layers[orb_index + 1 :]):
            if widget is self:
                continue
            left = max(cropped.x, screen_x)
            right = min(cropped.x + cropped.width, screen_x + width)
            if right <= left:
                continue
            local_x = left - region.x
            local_y = screen_y - region.y
            try:
                strips = widget.render_lines(
                    Region(local_x, local_y, right - left, 1)
                )
            except Exception:
                continue
            if not strips:
                continue
            strip_cells = _strip_to_cells(
                strips[0], right - left, fallback_style
            )
            offset = left - screen_x
            for index, (char, style) in enumerate(strip_cells):
                target = offset + index
                if target >= width:
                    break
                if target >= 0:
                    cells[target] = (char, style)
        return cells

    @staticmethod
    def _widget_signature(widget: object) -> tuple:
        if isinstance(widget, RichLog):
            return (
                "richlog",
                id(widget.lines),
                len(widget.lines),
                widget._start_line,
                widget._widest_line_width,
                widget.scroll_offset,
            )
        cache = getattr(widget, "_render_cache", None)
        if cache is not None:
            return ("cache", id(cache), id(cache.lines))
        return ("id", id(widget))

    def _scene_signature(self, crop: Region) -> tuple:
        """Cheap fingerprint of the widgets overlapping the crop."""
        try:
            screen = self.screen
            visible = screen._compositor.visible_widgets
            orb_region = self.region
        except Exception:
            return ()
        left = orb_region.x + crop.x
        top = orb_region.y + crop.y
        right = left + max(0, crop.width)
        bottom = top + max(0, crop.height)
        parts = []
        for widget, (region, clip) in visible.items():
            if widget is self:
                continue
            # Use the widget's actual on-screen region, not the screen-wide
            # clip rect, so unrelated widgets do not invalidate the orb.
            vis_left = max(region.x, clip.x)
            vis_top = max(region.y, clip.y)
            vis_right = min(region.x + region.width, clip.x + clip.width)
            vis_bottom = min(
                region.y + region.height, clip.y + clip.height
            )
            ix = min(vis_right, right)
            iy = min(vis_bottom, bottom)
            if ix <= max(vis_left, left) or iy <= max(vis_top, top):
                continue
            parts.append((id(widget), region, clip, self._widget_signature(widget)))
        parts.sort(key=lambda item: item[0])
        return tuple(parts)

    def _underlay_block(
        self,
        layers,
        screen_x: int,
        screen_y: int,
        width: int,
        height: int,
    ) -> list[list[tuple[str | None, Style]]]:
        """Return the real widget cells behind the orb for a whole block."""
        fallback_style = Style(bgcolor=Color.from_rgb(*self._palette[0]))
        block: list[list[tuple[str | None, Style]]] = [
            [(" ", fallback_style) for _ in range(width)]
            for _ in range(height)
        ]
        if width <= 0 or height <= 0:
            return block

        row_entries: list[list[tuple[object, object, object]]] = []
        spans: dict[tuple, list] = {}
        opaque_cache: dict[int, bool] = {}
        for local_y in range(height):
            sy = screen_y + local_y
            if sy < 0 or sy >= len(layers):
                row_entries.append([])
                continue
            row_layers = layers[sy]
            orb_index: int | None = None
            for index, (widget, _cropped, _region) in enumerate(row_layers):
                if widget is self:
                    orb_index = index
                    break
            if orb_index is None:
                row_entries.append([])
                continue
            behind = row_layers[orb_index + 1 :]
            needed: list[tuple[object, object, object]] = []
            covered: list[tuple[int, int]] = []
            for widget, cropped, region in behind:
                if widget is self:
                    continue
                left = max(cropped.x, screen_x)
                right = min(cropped.x + cropped.width, screen_x + width)
                if right <= left:
                    continue
                fully_covered = any(
                    cover_left <= left and right <= cover_right
                    for cover_left, cover_right in covered
                )
                if not fully_covered:
                    needed.append((widget, cropped, region))
                    key = (id(widget), cropped, region)
                    span = spans.get(key)
                    if span is None:
                        spans[key] = [
                            widget,
                            cropped,
                            region,
                            sy,
                            sy,
                            left,
                            right,
                        ]
                    else:
                        if sy < span[3]:
                            span[3] = sy
                        if sy > span[4]:
                            span[4] = sy
                        if left < span[5]:
                            span[5] = left
                        if right > span[6]:
                            span[6] = right
                widget_id = id(widget)
                opaque = opaque_cache.get(widget_id)
                if opaque is None:
                    try:
                        opaque = widget.background_colors[1].a >= 1.0
                    except Exception:
                        opaque = True
                    opaque_cache[widget_id] = opaque
                if opaque:
                    covered.append((left, right))
            row_entries.append(needed)

        signatures: dict[int, tuple] = {}

        def widget_signature(widget: object) -> tuple:
            widget_id = id(widget)
            signature = signatures.get(widget_id)
            if signature is None:
                signature = self._widget_signature(widget)
                signatures[widget_id] = signature
            return signature

        rendered: dict[tuple, tuple] = {}
        for key, span in spans.items():
            (
                widget,
                _cropped,
                region,
                min_y,
                max_y,
                min_left,
                max_right,
            ) = span
            local_x = min_left - region.x
            local_y = min_y - region.y
            crop_w = max_right - min_left
            crop_h = max_y - min_y + 1
            cache_key = (
                key,
                local_x,
                local_y,
                crop_w,
                crop_h,
                widget_signature(widget),
            )
            cells_rows = self._underlay_cache.get(cache_key)
            if cells_rows is None:
                try:
                    strips = widget.render_lines(
                        Region(local_x, local_y, crop_w, crop_h)
                    )
                except Exception:
                    continue
                if not strips:
                    continue
                cells_rows = [
                    _strip_to_cells(strip, crop_w, fallback_style)
                    for strip in strips
                ]
                if len(self._underlay_cache) > 128:
                    self._underlay_cache.clear()
                self._underlay_cache[cache_key] = cells_rows
            rendered[key] = (
                min_y,
                max_y,
                min_left,
                max_right,
                cells_rows,
            )

        for local_y, behind in enumerate(row_entries):
            sy = screen_y + local_y
            target_row = block[local_y]
            for widget, cropped, region in reversed(behind):
                if widget is self:
                    continue
                left = max(cropped.x, screen_x)
                right = min(cropped.x + cropped.width, screen_x + width)
                if right <= left:
                    continue
                data = rendered.get((id(widget), cropped, region))
                if data is None:
                    continue
                min_y, max_y, min_left, max_right, cells_rows = data
                if sy < min_y or sy > max_y:
                    continue
                cells_row = cells_rows[sy - min_y]
                start = left - min_left
                offset = left - screen_x
                count = min(right - left, len(cells_row) - start)
                for index in range(max(0, count)):
                    target = offset + index
                    if 0 <= target < width:
                        target_row[target] = cells_row[start + index]
        return block

    def render_lines(self, crop: Region) -> list[Strip]:
        """Draw only lit orb pixels over the real widgets underneath."""
        grid = self._current_draw_grid()
        cache_key = (
            self._grid_epoch,
            self._draw_grid_cache_key,
            crop.x,
            crop.y,
            crop.width,
            crop.height,
            self._scene_signature(crop),
        )
        cached = self._lines_cache.get(cache_key)
        if cached is not None:
            return cached
        strips = self._render_lines_uncached(crop, grid)
        if len(self._lines_cache) > 64:
            self._lines_cache.clear()
        self._lines_cache[cache_key] = strips
        return strips

    def _render_lines_uncached(
        self, crop: Region, grid: list[list[DrawCell | None]]
    ) -> list[Strip]:
        grid_rows = len(grid)
        grid_cols = len(grid[0]) if grid_rows else 0
        base_style = Style(bgcolor=Color.from_rgb(*self._palette[0]))
        layers = None
        orb_region = None
        try:
            screen = self.screen
            layers = screen._compositor.layers_visible
            orb_region = self.region
        except Exception:
            layers = None
            orb_region = None

        if layers is not None and orb_region is not None:
            under_block = self._underlay_block(
                layers,
                orb_region.x + crop.x,
                orb_region.y + crop.y,
                max(0, crop.width),
                max(0, crop.height),
            )
        else:
            under_block = [
                [(" ", base_style) for _ in range(max(0, crop.width))]
                for _ in range(max(0, crop.height))
            ]

        color_cache: dict[tuple[int, int, int], Color] = {}
        style_cache: dict[tuple, Style] = {}

        def styled_color(rgb: tuple[int, int, int]) -> Color:
            color = color_cache.get(rgb)
            if color is None:
                color = Color.from_rgb(*rgb)
                color_cache[rgb] = color
            return color

        palette_bg = styled_color(self._palette[0])
        strips: list[Strip] = []
        for local_row in range(max(0, crop.height)):
            gy = crop.y + local_row
            if gy < 0 or gy >= grid_rows:
                strips.append(Strip.blank(max(0, crop.width), base_style))
                continue
            under = under_block[local_row]

            segments: list[Segment] = []
            col = 0
            while col < crop.width:
                gx = crop.x + col
                draw = (
                    grid[gy][gx]
                    if 0 <= gy < grid_rows and 0 <= gx < grid_cols
                    else None
                )
                if draw is None:
                    under_char, under_style = under[col]
                    if under_char is None:
                        segments.append(Segment(" ", under_style))
                        col += 1
                        continue
                    char_width = cell_len(under_char)
                    if char_width == 2:
                        next_draw = (
                            grid[gy][gx + 1]
                            if 0 <= gx + 1 < grid_cols
                            else None
                        )
                        next_under = (
                            under[col + 1] if col + 1 < crop.width else None
                        )
                        if (
                            col + 1 < crop.width
                            and next_draw is None
                            and next_under is not None
                            and next_under[0] is None
                        ):
                            segments.append(
                                Segment(under_char, under_style)
                            )
                            col += 2
                            continue
                        segments.append(Segment(" ", under_style))
                        col += 1
                        continue
                    segments.append(Segment(under_char, under_style))
                    col += 1
                    continue

                char, fg_rgb, lower_rgb = draw
                if lower_rgb is None:
                    under_style = under[col][1] if col < len(under) else None
                    background = (
                        under_style.bgcolor
                        if under_style is not None
                        else None
                    )
                    if background is None:
                        background = palette_bg
                    style_key = (fg_rgb, id(background), background)
                    style = style_cache.get(style_key)
                    if style is None:
                        style = Style(
                            color=styled_color(fg_rgb),
                            bgcolor=background,
                        )
                        style_cache[style_key] = style
                else:
                    style_key = (fg_rgb, lower_rgb, None)
                    style = style_cache.get(style_key)
                    if style is None:
                        style = Style(
                            color=styled_color(fg_rgb),
                            bgcolor=styled_color(lower_rgb),
                        )
                        style_cache[style_key] = style
                segments.append(Segment(char, style))
                col += 1
            strips.append(Strip(segments, max(0, crop.width)))
        return strips

    def render(self) -> Text:
        if self._shrink is not None:
            return _draw_grid_to_text(self._current_draw_grid())
        grid = render_orb_grid(
            self._mode,
            self._time,
            self._pixel_scale,
            self._canvas_cols,
            self._canvas_rows,
            self._palette,
        )
        background = self._palette[0]
        return _orb_rich_text(grid, background)


class OrbPreview(Orb):
    """Live orb preview shown inside the /customize menu."""

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self._preview_rows = 8
        self._geometry_key: tuple | None = None
        self.display = False

    def set_preview_rows(self, rows: int) -> None:
        rows = max(1, int(rows))
        if rows != self._preview_rows:
            self._preview_rows = rows
            self._geometry_key = None
            self.styles.height = rows
            self.refresh()

    def show_mode(self, mode: str) -> None:
        mode = normalize_orb_mode(mode)
        if mode != self._mode:
            self._mode = mode
            self._geometry_key = None
        self._shrink = None
        self._time = 0.0
        self.styles.height = self._preview_rows
        self.display = True
        self._last_tick = monotonic()
        self._start_timer()
        self.refresh()

    def hide_preview(self) -> None:
        self._shrink = None
        self.display = False
        self._stop_timer()

    def _preview_size(self) -> tuple[int, int]:
        width = self.content_region.width
        if width <= 0:
            width = self.size.width
        if width <= 0 and self.parent is not None:
            width = self.parent.content_region.width
        if width <= 0:
            try:
                width = max(20, self.app.size.width - 3)
            except Exception:
                width = 30
        height = self._preview_rows
        if self.size.height > 0:
            height = min(height, self.size.height)
        return max(8, width), max(1, height)

    def _ensure_geometry(self, cols: int, rows: int) -> None:
        try:
            screen = self.screen
            screen_w = screen.size.width or self.app.size.width
            screen_h = screen.size.height or self.app.size.height
        except Exception:
            screen_w, screen_h = cols + 2, rows + 5
        key = (self._mode, cols, rows, screen_w, screen_h)
        if self._geometry_key == key:
            return
        # Same preferred scale as the full transition orb; only shrink
        # when the preview really cannot fit the available rows.
        preferred = orb_preferred_scale(screen_w, screen_h)
        max_cols = max(8, int(screen_w) - 2)
        scale, _fit_cols, _fit_rows = fit_orb_canvas(
            self._mode, preferred, min(cols, max_cols), rows
        )
        self._pixel_scale = max(0.10, scale)
        self._canvas_cols = cols
        self._canvas_rows = rows
        self._geometry_key = key

    def on_resize(self, event: object = None) -> None:
        self._geometry_key = None
        if self.display:
            self.refresh()

    def _orb_draw_grid(self) -> list[list[DrawCell | None]]:
        cols, rows = self._preview_size()
        self._ensure_geometry(cols, rows)
        return super()._orb_draw_grid()

    def render_lines(self, crop: Region) -> list[Strip]:
        # The preview sits inside its own dark panel and never covers
        # other widgets, so render it through its CSS background instead
        # of the transition orb's transparent underlay compositing.
        return super(Orb, self).render_lines(crop)

    def render(self) -> Text:
        cols, rows = self._preview_size()
        self._ensure_geometry(cols, rows)
        grid = render_orb_grid(
            self._mode,
            self._time,
            self._pixel_scale,
            self._canvas_cols,
            self._canvas_rows,
            self._palette,
        )
        return _orb_rich_text(grid, self._palette[0])


# ---------------------------------------------------------------------------
# Orb duration slider (horizontal, seven stops)
# ---------------------------------------------------------------------------

from typing import Callable


class OrbDurationSlider(Static):
    """Horizontal slider for the orb play duration with seven evenly spaced
    stops: 0.1s, 0.3s, 0.5s, 1s, 2s, 3s, 5s.  Default 1s.

    The slider renders a track with a position marker and stop labels.
    Tap or drag on the track moves to the nearest stop; Left/Right keys
    (handled by the screen) move between stops.  Value changes are reported
    through the ``on_change`` callback.
    """

    #: The seven duration stops (seconds).
    STOPS = (0.1, 0.3, 0.5, 1.0, 2.0, 3.0, 5.0)
    #: Index of the default stop (1.0s).
    DEFAULT_INDEX = 3

    def __init__(self, **kwargs) -> None:
        kwargs.setdefault("markup", False)
        super().__init__("", **kwargs)
        self._stop_index = self.DEFAULT_INDEX
        self._on_change: Callable[[float], None] | None = None
        self._press_x: int | None = None
        self.display = False

    @property
    def value(self) -> float:
        """Current duration in seconds (one of the STOPS)."""
        return self.STOPS[self._stop_index]

    @property
    def stop_index(self) -> int:
        return self._stop_index

    def set_on_change(self, callback: Callable[[float], None]) -> None:
        self._on_change = callback

    def on_unmount(self) -> None:
        self._on_change = None
        self._press_x = None

    def _notify(self) -> None:
        if self._on_change is not None:
            self._on_change(self.value)

    def set_value(self, seconds: float, call_callback: bool = True) -> None:
        """Snap to the nearest stop and optionally notify the callback."""
        target = float(seconds)
        best_index = 0
        best_diff = round(abs(self.STOPS[0] - target), 9)
        for index in range(1, len(self.STOPS)):
            diff = round(abs(self.STOPS[index] - target), 9)
            if diff < best_diff:
                best_diff = diff
                best_index = index
        if best_index != self._stop_index:
            self._stop_index = best_index
            self.refresh()
            if call_callback:
                self._notify()

    def move_next(self) -> None:
        """Move to the next stop (or stay at the last)."""
        if self._stop_index < len(self.STOPS) - 1:
            self._stop_index += 1
            self.refresh()
            self._notify()

    def move_previous(self) -> None:
        """Move to the previous stop (or stay at the first)."""
        if self._stop_index > 0:
            self._stop_index -= 1
            self.refresh()
            self._notify()

    def _track_layout(self, width: int) -> tuple[int, list[int]]:
        """Return ``(track_width, stop_positions)`` for the given width."""
        track_width = max(10, width - 4)
        num_stops = len(self.STOPS)
        # Leave room for the last stop label ("5s") at the right end so every
        # stop label is fully readable at 40 columns.
        last_label = len(f"{self.STOPS[-1]:g}s")
        span = max(1, track_width - last_label)
        stop_positions = [
            int(round(i * span / (num_stops - 1)))
            for i in range(num_stops)
        ]
        return track_width, stop_positions

    def render(self):
        from rich.text import Text

        width = max(10, self.size.width or 40)
        track_width, stop_positions = self._track_layout(width)
        current_pos = stop_positions[self._stop_index]
        current_value = self.STOPS[self._stop_index]

        accent = PALETTE["accent"]
        muted = PALETTE["muted"]

        # Row 1: label + current value.
        line1 = Text(no_wrap=True, overflow="crop")
        line1.append("Orb duration", style=f"bold {muted}")
        gap = max(1, width - len("Orb duration") - len(f"{current_value:g}s") - 2)
        line1.append(" " * gap)
        line1.append(f"{current_value:g}s", style=f"bold {accent}")

        # Row 2: track with position marker and stop ticks.
        line2 = Text(no_wrap=True, overflow="crop")
        stop_set = set(stop_positions)
        for x in range(track_width):
            if x == current_pos:
                line2.append("●", style=f"bold {accent}")
            elif x in stop_set:
                line2.append("┃", style=muted)
            else:
                line2.append("━", style=muted)

        # Row 3: stop labels.
        line3 = Text(no_wrap=True, overflow="crop")
        for x in range(track_width):
            ch = " "
            style = muted
            for index, pos in enumerate(stop_positions):
                label = f"{self.STOPS[index]:g}s"
                if pos <= x < pos + len(label):
                    ch = label[x - pos]
                    style = accent if index == self._stop_index else muted
                    break
            line3.append(ch, style=style)

        result = Text()
        result.append(line1)
        result.append("\n")
        result.append(line2)
        result.append("\n")
        result.append(line3)
        return result

    # -- mouse handling ---------------------------------------------------

    def _track_x_from_event(self, event) -> int | None:
        """Return the track column under the mouse event, or None."""
        try:
            # Mouse event x is relative to the widget; content starts after
            # the widget's left padding.
            inner_x = event.x - self.content_offset.x
        except Exception:
            return None
        if inner_x is None:
            return None
        width = max(10, self.size.width or 40)
        track_width, _ = self._track_layout(width)
        if 0 <= inner_x < track_width:
            return inner_x
        return None

    def _nearest_stop(self, x: int) -> int:
        """Return the stop index nearest to track column ``x``."""
        width = max(10, self.size.width or 40)
        _, stop_positions = self._track_layout(width)
        best_index = 0
        best_dist = abs(stop_positions[0] - x)
        for index in range(1, len(stop_positions)):
            dist = abs(stop_positions[index] - x)
            if dist < best_dist:
                best_dist = dist
                best_index = index
        return best_index

    async def _on_mouse_down(self, event) -> None:
        if event.button != 1:
            return
        x = self._track_x_from_event(event)
        if x is not None:
            self._press_x = x
            self._stop_index = self._nearest_stop(x)
            self.refresh()
            self._notify()
        self.capture_mouse()
        event.stop()

    async def _on_mouse_move(self, event) -> None:
        # Only respond to drags while the mouse is captured on this slider.
        if self._press_x is None:
            return
        x = self._track_x_from_event(event)
        if x is not None:
            self._stop_index = self._nearest_stop(x)
            self.refresh()
            self._notify()
        event.stop()

    async def _on_mouse_up(self, event) -> None:
        if event.button != 1:
            return
        self._press_x = None
        self.release_mouse()
        event.stop()


__all__ = [
    "ActivitySpinner",
    "DEFAULT_ORB_DURATION",
    "DEFAULT_ORB_MODE",
    "DEFAULT_SPINNER_SPEED",
    "KeyHints",
    "MAX_SPINNER_SPEED",
    "MIN_SPINNER_SPEED",
    "MODEL_THINKING_FRAME_INTERVAL",
    "ORB_THINKING_FRAME_INTERVAL",
    "ORB_DURATION_STOPS",
    "ORB_FRAME_INTERVAL",
    "ORB_MODES",
    "Orb",
    "OrbDurationSlider",
    "OrbPreview",
    "OutputLog",
    "STATUS_BAR_HEIGHT",
    "STATUS_CLOCK_WIDTH",
    "STATUS_TITLE",
    "SpinnerState",
    "StatusBar",
    "build_spinner_text",
    "build_status_bar_text",
    "format_clock",
    "SPINNER_BODY_WIDTH",
    "SPINNER_CYCLE_FRAMES",
    "SPINNER_CYCLE_SECONDS",
    "SPINNER_HEAD_CELL",
    "SPINNER_OPACITIES",
    "SPINNER_SPEED_SECONDS",
    "SPINNER_STEP_INTERVAL",
    "advance_spinner",
    "sgr_to_rich_text",
    "spinner_cells",
    "spinner_cycle_frames_for_level",
    "spinner_cycle_head",
    "spinner_cycle_seconds",
    "spinner_frame",
    "spinner_left_head",
    "start_spinner_state",
]
