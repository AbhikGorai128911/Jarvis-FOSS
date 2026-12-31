"""Reusable Textual widgets for Jarvis-FOSS."""

from __future__ import annotations

from dataclasses import dataclass, replace

from rich.color import Color
from rich.style import Style
from rich.text import Text

from textual.timer import Timer
from textual.widgets import Label, RichLog, Static

from jarvis_foss.platforms.ansi import SgrState, sgr_runs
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
        self._preview_requested = False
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

    def _refresh_frame(self) -> None:
        self.refresh()

    def _start(self) -> None:
        width = self._render_width()
        self._pending_start = False
        self._state = start_spinner_state(width)
        self._animating = True
        self.display = True
        self._refresh_frame()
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
            self._refresh_frame()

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


class KeyHints(Label):
    """Bottom key hint strip."""

    def __init__(self, **kwargs) -> None:
        super().__init__("^Q Quit  |  Enter Run", **kwargs)


__all__ = [
    "ActivitySpinner",
    "DEFAULT_SPINNER_SPEED",
    "KeyHints",
    "MAX_SPINNER_SPEED",
    "MIN_SPINNER_SPEED",
    "OutputLog",
    "SpinnerState",
    "SPINNER_BODY_WIDTH",
    "SPINNER_CYCLE_FRAMES",
    "SPINNER_CYCLE_SECONDS",
    "SPINNER_HEAD_CELL",
    "SPINNER_OPACITIES",
    "SPINNER_SPEED_SECONDS",
    "SPINNER_STEP_INTERVAL",
    "advance_spinner",
    "build_spinner_text",
    "spinner_cells",
    "spinner_cycle_frames_for_level",
    "spinner_cycle_head",
    "spinner_cycle_seconds",
    "spinner_frame",
    "spinner_left_head",
    "start_spinner_state",
    "sgr_to_rich_text",
]
