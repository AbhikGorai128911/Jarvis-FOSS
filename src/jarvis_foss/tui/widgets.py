"""Reusable Textual widgets for Jarvis-FOSS."""

from __future__ import annotations

from dataclasses import dataclass, replace

from rich.text import Text

from textual.timer import Timer
from textual.widgets import Label, RichLog, Static

from jarvis_foss.tui.theme import PALETTE

#: The spinner head glyph and the fade of the five trail cells behind it.
SPINNER_HEAD_CELL = "■"
SPINNER_OPACITIES = (1.0, 0.8, 0.6, 0.45, 0.3, 0.2)
SPINNER_BODY_WIDTH = len(SPINNER_OPACITIES)  # head + 5 trail cells

#: One left-to-right-and-back cycle lasts about 1.6s at any width.
SPINNER_CYCLE_SECONDS = 1.6
SPINNER_STEP_INTERVAL = 0.03
SPINNER_CYCLE_FRAMES = max(
    1, round(SPINNER_CYCLE_SECONDS / SPINNER_STEP_INTERVAL)
)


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


def spinner_cycle_head(tick: int, width: int) -> int:
    """Head column for a cycle tick (left -> right -> left)."""
    if width <= 0:
        return -1
    left = spinner_left_head(width)
    right = width - 1
    if right <= left:
        return left
    frame = tick % SPINNER_CYCLE_FRAMES
    progress = frame / max(1, SPINNER_CYCLE_FRAMES - 1)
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
    state: SpinnerState, width: int, running_count: int
) -> SpinnerState:
    """Advance the spinner state by one frame without any real-time I/O."""
    if state.phase == "hidden" or width <= 0:
        return state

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
        if tick >= SPINNER_CYCLE_FRAMES:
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
            head=spinner_cycle_head(tick, width),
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
    state: SpinnerState, width: int
) -> tuple[tuple[int, float], ...]:
    """Pure frame logic: map spinner state + width to visible cells."""
    if state.phase == "hidden" or width <= 0:
        return ()
    if state.phase == "cycle":
        head = spinner_cycle_head(state.cycle_tick, width)
        direction = (
            1 if state.cycle_tick <= SPINNER_CYCLE_FRAMES // 2 else -1
        )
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

    def __init__(self, **kwargs) -> None:
        kwargs.setdefault("markup", False)
        super().__init__("", **kwargs)
        self._state = SpinnerState()
        self._running_count = 0
        self._ready = True
        self._animating = False
        self._animation_timer: Timer | None = None
        self.display = False

    @property
    def running_count(self) -> int:
        return self._running_count

    @property
    def is_animating(self) -> bool:
        return self._animating

    def set_ready(self, ready: bool) -> None:
        """Allow/disallow starting while the input bar is still sliding."""
        self._ready = ready
        if ready and self._running_count > 0 and not self._animating:
            self._start()

    def add_command(self) -> None:
        """Mark another backend command as active."""
        self._running_count += 1
        if self._ready and not self._animating:
            self._start()

    def remove_command(self) -> None:
        """Mark one backend command as finished."""
        if self._running_count > 0:
            self._running_count -= 1

    def reset(self) -> None:
        """Hide at once, stop the timer, and forget running commands."""
        self._running_count = 0
        self._ready = True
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
            return spinner_cycle_head(self._state.cycle_tick, self._render_width())
        return self._state.head

    def render(self) -> Text:
        width = self._render_width()
        return build_spinner_text(spinner_frame(self._state, width), width)

    def _refresh_frame(self) -> None:
        self.refresh()

    def _start(self) -> None:
        width = self._render_width()
        self._state = start_spinner_state(width)
        self._animating = True
        self.display = True
        self._refresh_frame()
        if self._animation_timer is not None:
            self._animation_timer.stop()
        self._animation_timer = self.set_interval(
            self.STEP_INTERVAL, self._tick
        )

    def _stop_and_hide(self) -> None:
        if self._animation_timer is not None:
            self._animation_timer.stop()
            self._animation_timer = None
        self._animating = False
        self._state = SpinnerState()
        self.display = False

    def _tick(self) -> None:
        if not self._animating:
            return
        width = self._render_width()
        next_state = advance_spinner(
            self._state, width, self._running_count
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


class OutputLog(RichLog):
    """Scrollable command output log.

    Uses Rich Text, wraps long lines to fit narrow screens, and never
    interprets user input as markup.
    """

    def __init__(self, *args, wrap: bool = True, **kwargs) -> None:
        super().__init__(*args, wrap=wrap, min_width=1, **kwargs)

    def write_line(self, text: str, style: str | None = None) -> None:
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
    "KeyHints",
    "OutputLog",
    "SpinnerState",
    "SPINNER_BODY_WIDTH",
    "SPINNER_CYCLE_FRAMES",
    "SPINNER_CYCLE_SECONDS",
    "SPINNER_HEAD_CELL",
    "SPINNER_OPACITIES",
    "SPINNER_STEP_INTERVAL",
    "advance_spinner",
    "build_spinner_text",
    "spinner_cells",
    "spinner_cycle_head",
    "spinner_frame",
    "spinner_left_head",
    "start_spinner_state",
]
