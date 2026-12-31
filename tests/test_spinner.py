"""Headless and pure-frame tests for the input-bar activity spinner."""

from __future__ import annotations

import asyncio
import unittest
from unittest.mock import patch

from textual.widgets import Input

from jarvis_foss.core.models import BatteryInfo
from jarvis_foss.tui.app import JarvisApp
from jarvis_foss.tui.theme import PALETTE
from jarvis_foss.tui.widgets import (
    ActivitySpinner,
    SPINNER_CYCLE_FRAMES,
    SPINNER_CYCLE_SECONDS,
    SPINNER_HEAD_CELL,
    SPINNER_OPACITIES,
    SPINNER_STEP_INTERVAL,
    SpinnerState,
    advance_spinner,
    build_spinner_text,
    spinner_cells,
    spinner_cycle_head,
    spinner_frame,
    spinner_left_head,
    start_spinner_state,
)
from tests.fake_platform import FakePlatform


class TestSpinnerFrameLogic(unittest.TestCase):
    """Pure frame logic tests that never touch real time or Textual."""

    def test_look_is_head_plus_five_fading_cells_no_dots(self) -> None:
        self.assertEqual(SPINNER_HEAD_CELL, "■")
        self.assertEqual(
            SPINNER_OPACITIES, (1.0, 0.8, 0.6, 0.45, 0.3, 0.2)
        )
        cells = spinner_cells(5, 10)
        self.assertEqual(
            cells,
            (
                (0, 0.2),
                (1, 0.3),
                (2, 0.45),
                (3, 0.6),
                (4, 0.8),
                (5, 1.0),
            ),
        )
        text = build_spinner_text(cells, 10)
        self.assertEqual(text.plain, "■■■■■■    ")
        self.assertEqual(len(text.plain), 10)
        self.assertNotIn("·", text.plain)
        self.assertEqual(
            text.spans[-1].style.lower(), PALETTE["cyan"].lower()
        )
        self.assertEqual(len({span.style for span in text.spans}), 6)

    def test_entry_emerges_one_cell_at_a_time(self) -> None:
        state = start_spinner_state(35)
        counts: list[int] = []
        for _ in range(6):
            cells = spinner_frame(state, 35)
            counts.append(len(cells))
            self.assertEqual(
                [column for column, _ in cells],
                list(range(len(cells))),
            )
            state = advance_spinner(state, 35, 1)
        self.assertEqual(counts, [1, 2, 3, 4, 5, 6])
        self.assertEqual(state.phase, "cycle")
        self.assertEqual(state.cycle_tick, 1)

    def test_entry_head_is_first_then_trail_emerges_behind(self) -> None:
        width = 35
        state = start_spinner_state(width)
        expected = (
            ((0, 1.0),),
            ((0, 0.8), (1, 1.0)),
            ((0, 0.6), (1, 0.8), (2, 1.0)),
        )
        for frame in expected:
            self.assertEqual(spinner_frame(state, width), frame)
            bright = [
                column
                for column, opacity in spinner_frame(state, width)
                if opacity == 1.0
            ]
            self.assertEqual(bright, [max(c for c, _ in frame)])
            state = advance_spinner(state, width, 1)

    def test_head_is_front_when_moving_right(self) -> None:
        width = 35
        for tick in (10, 20):
            state = SpinnerState(
                phase="cycle",
                head=spinner_cycle_head(tick, width),
                cycle_tick=tick,
                completed_cycles=0,
            )
            cells = spinner_frame(state, width)
            columns = [column for column, _ in cells]
            bright = [
                column for column, opacity in cells if opacity == 1.0
            ]
            self.assertEqual(len(bright), 1)
            self.assertEqual(bright[0], max(columns))
            self.assertEqual(
                [opacity for _, opacity in cells],
                list(reversed(SPINNER_OPACITIES)),
            )
            self.assertEqual(
                columns, list(range(columns[-1] - 5, columns[-1] + 1))
            )

    def test_head_is_front_when_moving_left(self) -> None:
        width = 35
        for tick in (35, 40):
            state = SpinnerState(
                phase="cycle",
                head=spinner_cycle_head(tick, width),
                cycle_tick=tick,
                completed_cycles=0,
            )
            cells = spinner_frame(state, width)
            columns = [column for column, _ in cells]
            bright = [
                column for column, opacity in cells if opacity == 1.0
            ]
            self.assertEqual(len(bright), 1)
            self.assertEqual(bright[0], min(columns))
            self.assertEqual(
                [opacity for _, opacity in cells],
                list(SPINNER_OPACITIES),
            )
            self.assertEqual(
                columns, list(range(columns[0], columns[0] + 6))
            )

    def test_turn_flips_head_to_front_and_brighter_overlap_wins(self) -> None:
        width = 35
        # Right endpoint: moving right, then turning to move left.
        at_end = SpinnerState(
            phase="cycle",
            head=spinner_cycle_head(SPINNER_CYCLE_FRAMES // 2, width),
            cycle_tick=SPINNER_CYCLE_FRAMES // 2,
            completed_cycles=0,
        )
        after = SpinnerState(
            phase="cycle",
            head=spinner_cycle_head(SPINNER_CYCLE_FRAMES // 2 + 1, width),
            cycle_tick=SPINNER_CYCLE_FRAMES // 2 + 1,
            completed_cycles=0,
        )
        end_map = dict(spinner_frame(at_end, width))
        after_cells = spinner_frame(after, width)
        after_map = dict(after_cells)
        self.assertEqual(
            [c for c, o in end_map.items() if o == 1.0], [max(end_map)]
        )
        head_after = [c for c, o in after_cells if o == 1.0]
        self.assertEqual(head_after, [min(after_map)])
        self.assertLess(head_after[0], max(end_map))
        # The new head turns onto a cell that was a faded trail cell.
        self.assertIn(head_after[0], end_map)
        self.assertLess(end_map[head_after[0]], 1.0)
        self.assertEqual(after_map[head_after[0]], 1.0)

        # Left endpoint: moving left, then turning to move right.
        left_before = SpinnerState(
            phase="cycle",
            head=spinner_cycle_head(SPINNER_CYCLE_FRAMES - 1, width),
            cycle_tick=SPINNER_CYCLE_FRAMES - 1,
            completed_cycles=1,
        )
        left_after = SpinnerState(
            phase="cycle",
            head=spinner_cycle_head(0, width),
            cycle_tick=0,
            completed_cycles=1,
        )
        left_before_cells = spinner_frame(left_before, width)
        left_after_cells = spinner_frame(left_after, width)
        self.assertEqual(
            [c for c, o in left_before_cells if o == 1.0],
            [min(c for c, _ in left_before_cells)],
        )
        self.assertEqual(
            [c for c, o in left_after_cells if o == 1.0],
            [max(c for c, _ in left_after_cells)],
        )
        overlap = dict(left_before_cells)[
            next(c for c, o in left_after_cells if o == 1.0)
        ]
        self.assertEqual(overlap, 1.0)

    def test_exit_head_leads_and_trail_disappears_after_it(self) -> None:
        width = 35
        state = SpinnerState(
            phase="exit", head=spinner_left_head(width), completed_cycles=1
        )
        frames = []
        while state.phase != "hidden":
            cells = spinner_frame(state, width)
            frames.append((state.head, cells))
            if state.head >= 0:
                bright = [c for c, o in cells if o == 1.0]
                self.assertEqual(bright, [min(c for c, _ in cells)])
                self.assertEqual(bright, [state.head])
            else:
                self.assertTrue(all(o < 1.0 for _, o in cells))
                self.assertEqual(cells[0][0], 0)
            state = advance_spinner(state, width, 0)
        self.assertEqual(spinner_frame(state, width), ())
        # Head exits first, then only the fading trail remains at the border.
        headless = [(h, cells) for h, cells in frames if h < 0]
        self.assertEqual([h for h, _ in headless], [-1, -2, -3, -4, -5])
        self.assertEqual(
            [[o for _, o in cells] for _, cells in headless],
            [
                [0.8, 0.6, 0.45, 0.3, 0.2],
                [0.6, 0.45, 0.3, 0.2],
                [0.45, 0.3, 0.2],
                [0.3, 0.2],
                [0.2],
            ],
        )

    def test_clipping_and_invalid_dimensions(self) -> None:
        self.assertEqual(spinner_cells(-1, 35), ())
        self.assertEqual(spinner_cells(0, 0), ())
        self.assertEqual(spinner_frame(SpinnerState(), 35), ())
        self.assertEqual(
            spinner_cells(5, 3),
            ((0, 0.2), (1, 0.3), (2, 0.45)),
        )

    def test_cycle_left_to_right_and_back_in_about_1_6s(self) -> None:
        self.assertEqual(SPINNER_STEP_INTERVAL, 0.03)
        duration = SPINNER_CYCLE_FRAMES * SPINNER_STEP_INTERVAL
        self.assertAlmostEqual(duration, SPINNER_CYCLE_SECONDS, delta=0.05)
        for width in (35, 53):
            left = spinner_left_head(width)
            right = width - 1
            heads = [
                spinner_cycle_head(tick, width)
                for tick in range(SPINNER_CYCLE_FRAMES)
            ]
            self.assertEqual(heads[0], left)
            self.assertEqual(max(heads), right)
            self.assertEqual(heads[-1], left)
            midpoint = SPINNER_CYCLE_FRAMES // 2
            self.assertEqual(heads[: midpoint + 1], sorted(heads[: midpoint + 1]))
            self.assertEqual(
                heads[midpoint:], sorted(heads[midpoint:], reverse=True)
            )
            for head in heads:
                cells = spinner_cells(head, width)
                self.assertTrue(all(0 <= col < width for col, _ in cells))

    def test_stop_finishes_a_full_cycle_then_exits_left(self) -> None:
        width = 35
        state = start_spinner_state(width)
        while state.phase == "enter":
            state = advance_spinner(state, width, 0)
        self.assertEqual(state.phase, "cycle")
        self.assertEqual(state.completed_cycles, 0)
        while state.phase == "cycle":
            state = advance_spinner(state, width, 0)
        self.assertEqual(state.phase, "exit")
        self.assertGreaterEqual(state.completed_cycles, 1)
        heads = [state.head]
        while state.phase == "exit":
            state = advance_spinner(state, width, 0)
            if state.phase == "exit":
                heads.append(state.head)
        self.assertEqual(state.phase, "hidden")
        self.assertEqual(heads, sorted(heads, reverse=True))
        self.assertEqual(advance_spinner(state, width, 0), state)

    def test_running_command_keeps_state_and_cancels_exit(self) -> None:
        width = 35
        state = SpinnerState(
            phase="cycle", head=12, cycle_tick=10, completed_cycles=2
        )
        continued = advance_spinner(state, width, 1)
        self.assertEqual(continued.phase, "cycle")
        self.assertEqual(continued.cycle_tick, 11)
        self.assertEqual(continued.completed_cycles, 2)
        exiting = SpinnerState(
            phase="exit", head=3, cycle_tick=0, completed_cycles=2
        )
        resumed = advance_spinner(exiting, width, 1)
        self.assertEqual(resumed.phase, "enter")
        self.assertEqual(resumed.head, 3)
        self.assertEqual(resumed.completed_cycles, 2)
        # The bright head stays in the same column, so re-entry does not
        # jump back to the left edge.
        exiting_head = [
            column
            for column, opacity in spinner_frame(exiting, width)
            if opacity == 1.0
        ]
        resumed_head = [
            column
            for column, opacity in spinner_frame(resumed, width)
            if opacity == 1.0
        ]
        self.assertEqual(exiting_head, [3])
        self.assertEqual(resumed_head, exiting_head)


class SlowPlatform(FakePlatform):
    """Fake platform whose battery command waits for explicit release."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.started: list[asyncio.Event] = []
        self.release: list[asyncio.Event] = []
        self.error_indices: set[int] = set()

    async def get_battery(self):
        self.battery_calls += 1
        index = len(self.started)
        started = asyncio.Event()
        release = asyncio.Event()
        self.started.append(started)
        self.release.append(release)
        started.set()
        await release.wait()
        if index in self.error_indices:
            from jarvis_foss.platforms.base import PlatformError

            raise PlatformError("battery failed")
        return self._battery


class TestActivitySpinnerHeadless(unittest.IsolatedAsyncioTestCase):
    """Headless tests for spinner placement, scheduling, and lifecycle."""

    async def asyncSetUp(self) -> None:
        self.platform = SlowPlatform(
            battery=BatteryInfo(percentage=85, status="CHARGING")
        )
        self.app = JarvisApp(platform=self.platform)

    async def _submit_now(self, text: str) -> None:
        input_widget = self.app.screen.query_one("#command-input", Input)
        input_widget.value = text
        input_widget.focus()
        self.app.screen.on_input_submitted(Input.Submitted(input_widget, text))
        await asyncio.sleep(0.01)

    async def _wait_until(self, predicate, timeout: float = 1.0) -> None:
        deadline = asyncio.get_running_loop().time() + timeout
        while not predicate():
            if asyncio.get_running_loop().time() >= deadline:
                self.fail("Timed out waiting for condition")
            await asyncio.sleep(0.01)

    def _fast_spinner(self):
        return self._timed_spinner(6, 0.03)

    def _timed_spinner(self, frames: int, seconds: float):
        return (
            patch(
                "jarvis_foss.tui.widgets.spinner_cycle_frames_for_level",
                return_value=frames,
            ),
            patch(
                "jarvis_foss.tui.widgets.spinner_cycle_seconds",
                return_value=seconds,
            ),
            patch.object(
                ActivitySpinner, "STEP_INTERVAL", seconds / max(1, frames)
            ),
        )

    async def test_layout_look_reply_then_hide_40_and_56(self) -> None:
        for cols in (40, 56):
            with self.subTest(cols=cols):
                platform = SlowPlatform(
                    battery=BatteryInfo(percentage=85, status="CHARGING")
                )
                app = JarvisApp(platform=platform)
                cycle_patch, seconds_patch, interval_patch = (
                    self._fast_spinner()
                )
                with cycle_patch, seconds_patch, interval_patch:
                    async with app.run_test(size=(cols, 20)) as pilot:
                        await pilot.pause(0.01)
                        self.app = app
                        self.platform = platform
                        screen = app.screen
                        spinner = screen.query_one(
                            "#activity-spinner", ActivitySpinner
                        )
                        input_bar = screen.query_one("#input-bar")
                        input_widget = screen.query_one(
                            "#command-input", Input
                        )
                        self.assertFalse(spinner.display)
                        self.assertFalse(spinner.is_animating)
                        self.assertEqual(spinner.running_count, 0)
                        home_bar_region = input_bar.region
                        home_input_region = input_widget.region
                        self.assertEqual(home_bar_region.x, 1)
                        self.assertEqual(home_bar_region.width, cols - 2)

                        await self._submit_now("battery")
                        await asyncio.wait_for(
                            platform.started[0].wait(), timeout=1
                        )
                        # Starts only after the home slide finishes.
                        self.assertTrue(screen._slide_in_progress)
                        self.assertFalse(spinner.display)
                        self.assertFalse(spinner.is_animating)

                        await pilot.wait_for_animation()
                        await self._wait_until(
                            lambda: spinner.display and spinner.is_animating
                        )
                        self.assertEqual(spinner.running_count, 1)
                        self.assertEqual(input_bar.region.height, 3)
                        self.assertEqual(input_bar.region.x, home_bar_region.x)
                        self.assertEqual(
                            input_bar.region.width, home_bar_region.width
                        )
                        self.assertEqual(input_widget.region.height, 1)
                        self.assertEqual(
                            input_widget.region.y, input_bar.region.y + 1
                        )
                        # The input text did not move sideways when the
                        # spinner track was widened against the left bar.
                        self.assertEqual(
                            input_widget.region.x, home_input_region.x
                        )
                        self.assertEqual(
                            input_widget.region.width, home_input_region.width
                        )
                        self.assertEqual(spinner.region.height, 1)
                        self.assertEqual(
                            spinner.region.y, input_bar.region.y + 2
                        )
                        self.assertEqual(
                            spinner.region.bottom, input_bar.region.bottom
                        )
                        # The track is flush against the green left bar and
                        # runs all the way to the right edge of the box.
                        self.assertEqual(
                            spinner.region.x, input_bar.content_region.x
                        )
                        self.assertEqual(
                            spinner.region.x, input_bar.region.x + 1
                        )
                        self.assertEqual(
                            spinner.region.x, input_widget.region.x - 1
                        )
                        self.assertEqual(
                            spinner.region.x + spinner.region.width,
                            input_bar.region.x + input_bar.region.width,
                        )
                        self.assertEqual(
                            spinner.region.width,
                            input_bar.content_region.width,
                        )
                        self.assertEqual(
                            spinner.region.width, input_bar.region.width - 1
                        )
                        self.assertLessEqual(spinner.region.width, cols)

                        await self._wait_until(
                            lambda: spinner._state.phase == "cycle"
                            and spinner._state.cycle_tick >= 1
                        )
                        rendered = spinner.render().plain
                        self.assertEqual(len(rendered), spinner.region.width)
                        self.assertEqual(rendered.count("■"), 6)
                        self.assertTrue(set(rendered) <= {"■", " "})

                        platform.release[0].set()
                        output = screen.query_one("#output")
                        await self._wait_until(
                            lambda: "Battery: 85%"
                            in "\n".join(line.text for line in output.lines)
                        )
                        # The actual reply is already visible while the
                        # spinner finishes its current cycle.
                        self.assertTrue(spinner.display)
                        await self._wait_until(lambda: not spinner.display)
                        self.assertFalse(spinner.is_animating)
                        self.assertEqual(spinner.running_count, 0)
                        self.assertIsNone(spinner._animation_timer)

    async def test_concurrent_commands_error_and_clear(self) -> None:
        cycle_patch, seconds_patch, interval_patch = (
            self._fast_spinner()
        )
        with cycle_patch, seconds_patch, interval_patch:
            async with self.app.run_test(size=(40, 20)) as pilot:
                await pilot.pause(0.01)
                screen = self.app.screen
                spinner = screen.query_one(
                    "#activity-spinner", ActivitySpinner
                )
                # Slash commands never show the spinner.
                await self._submit_now("/help")
                await pilot.wait_for_animation()
                await pilot.pause(0.01)
                self.assertFalse(spinner.display)
                self.assertEqual(spinner.running_count, 0)

                # At the bottom the spinner starts straight away, with no
                # repeated slide.
                input_bar = screen.query_one("#input-bar")
                self.assertFalse(screen._slide_in_progress)
                self.assertFalse(
                    self.app.animator.is_being_animated(input_bar, "offset")
                )
                await self._submit_now("battery")
                await asyncio.wait_for(
                    self.platform.started[0].wait(), timeout=1
                )
                self.assertFalse(screen._slide_in_progress)
                self.assertFalse(
                    self.app.animator.is_being_animated(input_bar, "offset")
                )
                await self._wait_until(lambda: spinner.display)
                await self._wait_until(
                    lambda: spinner._state.phase == "cycle"
                )
                before = spinner._state
                await self._submit_now("battery")
                await asyncio.wait_for(
                    self.platform.started[1].wait(), timeout=1
                )
                self.assertEqual(spinner.running_count, 2)
                self.assertTrue(spinner.display)
                self.assertTrue(spinner.is_animating)
                self.assertNotEqual(spinner._state.phase, "enter")
                self.assertIsNotNone(before)

                self.platform.release[0].set()
                await self._wait_until(lambda: spinner.running_count == 1)
                self.assertTrue(spinner.display)
                self.assertTrue(spinner.is_animating)

                self.platform.error_indices.add(1)
                self.platform.release[1].set()
                output = screen.query_one("#output")
                await self._wait_until(
                    lambda: "battery failed"
                    in "\n".join(line.text for line in output.lines)
                )
                self.assertEqual(spinner.running_count, 0)
                await self._wait_until(lambda: not spinner.display)
                self.assertFalse(spinner.is_animating)
                self.assertIsNone(spinner._animation_timer)

                # /clear during a running command hides it at once.
                await self._submit_now("battery")
                await asyncio.wait_for(
                    self.platform.started[2].wait(), timeout=1
                )
                await self._wait_until(lambda: spinner.display)
                await self._submit_now("/clear")
                self.assertFalse(spinner.display)
                self.assertFalse(spinner.is_animating)
                self.assertEqual(spinner.running_count, 0)
                self.assertIsNone(spinner._animation_timer)
                self.assertTrue(screen.has_class("home"))
                self.platform.release[2].set()
                await asyncio.sleep(0.02)
                self.assertFalse(spinner.display)
                self.assertFalse(spinner.is_animating)

    async def test_fast_command_during_slide_gets_full_cycle(self) -> None:
        for cols in (40, 56):
            with self.subTest(cols=cols):
                platform = SlowPlatform(
                    battery=BatteryInfo(
                        percentage=85, status="CHARGING"
                    )
                )
                app = JarvisApp(platform=platform)
                cycle_patch, seconds_patch, interval_patch = (
                    self._timed_spinner(10, 0.1)
                )
                with cycle_patch, seconds_patch, interval_patch, patch(
                    "jarvis_foss.tui.screens.HOME_SLIDE_DURATION", 0.5
                ):
                    async with app.run_test(size=(cols, 20)) as pilot:
                        await pilot.pause(0.01)
                        self.app = app
                        self.platform = platform
                        screen = app.screen
                        spinner = screen.query_one(
                            "#activity-spinner", ActivitySpinner
                        )
                        output = screen.query_one("#output")

                        await self._submit_now("battery")
                        await asyncio.wait_for(
                            platform.started[0].wait(), timeout=1
                        )
                        platform.release[0].set()
                        # The reply is printed immediately, during the slide.
                        await self._wait_until(
                            lambda: "Battery: 85%"
                            in "\n".join(line.text for line in output.lines),
                            timeout=1,
                        )
                        self.assertTrue(screen._slide_in_progress)
                        self.assertFalse(spinner.display)
                        self.assertEqual(spinner.running_count, 0)

                        # After the slide the spinner still plays enter, one
                        # full cycle, and exit for the finished command.
                        await self._wait_until(
                            lambda: not screen._slide_in_progress, timeout=2
                        )
                        await self._wait_until(
                            lambda: spinner.display and spinner.is_animating,
                            timeout=1,
                        )
                        self.assertEqual(spinner.running_count, 0)
                        await self._wait_until(
                            lambda: spinner._state.phase == "cycle",
                            timeout=1,
                        )
                        await self._wait_until(
                            lambda: spinner._state.phase == "exit",
                            timeout=2,
                        )
                        self.assertGreaterEqual(
                            spinner._state.completed_cycles, 1
                        )
                        await self._wait_until(
                            lambda: not spinner.display, timeout=2
                        )
                        self.assertFalse(spinner.is_animating)
                        self.assertEqual(spinner.running_count, 0)
                        self.assertIsNone(spinner._animation_timer)

    async def test_new_command_during_exit_reenters_from_same_head(
        self,
    ) -> None:
        platform = SlowPlatform(
            battery=BatteryInfo(percentage=85, status="CHARGING")
        )
        app = JarvisApp(platform=platform)
        cycle_patch, seconds_patch, interval_patch = self._timed_spinner(
            6, 0.24
        )
        with cycle_patch, seconds_patch, interval_patch:
            async with app.run_test(size=(40, 20)) as pilot:
                await pilot.pause(0.01)
                self.app = app
                self.platform = platform
                screen = app.screen
                spinner = screen.query_one(
                    "#activity-spinner", ActivitySpinner
                )
                input_widget = screen.query_one("#command-input", Input)

                await self._submit_now("/help")
                await self._wait_until(
                    lambda: not screen._slide_in_progress, timeout=2
                )

                input_widget.value = "battery"
                screen.on_input_submitted(
                    Input.Submitted(input_widget, "battery")
                )
                await self._wait_until(
                    lambda: len(platform.started) >= 1, timeout=1
                )
                await asyncio.wait_for(
                    platform.started[0].wait(), timeout=1
                )
                platform.release[0].set()
                await self._wait_until(
                    lambda: spinner._state.phase == "exit"
                    and 1 <= spinner._state.head <= 4,
                    timeout=3,
                )
                head_before = spinner._state.head

                # A new command arrives while the spinner is leaving.
                input_widget.value = "battery"
                screen.on_input_submitted(
                    Input.Submitted(input_widget, "battery")
                )
                self.assertEqual(spinner.running_count, 1)
                self.assertTrue(spinner.display)
                self.assertTrue(spinner.is_animating)
                self.assertEqual(spinner._state.phase, "exit")
                self.assertEqual(spinner._state.head, head_before)
                # Next frame re-enters from the current head, not from 0.
                spinner._tick()
                self.assertEqual(spinner._state.phase, "enter")
                self.assertEqual(spinner._state.head, head_before)

                await self._wait_until(
                    lambda: len(platform.started) >= 2, timeout=1
                )
                await asyncio.wait_for(
                    platform.started[1].wait(), timeout=1
                )
                platform.release[1].set()
                await self._wait_until(
                    lambda: not spinner.display, timeout=3
                )
                self.assertFalse(spinner.is_animating)
                self.assertEqual(spinner.running_count, 0)

    async def test_clear_during_slide_returns_home_instantly(self) -> None:
        platform = SlowPlatform(
            battery=BatteryInfo(percentage=85, status="CHARGING")
        )
        app = JarvisApp(platform=platform)
        with patch("jarvis_foss.tui.screens.HOME_SLIDE_DURATION", 0.5):
            async with app.run_test(size=(40, 20)) as pilot:
                await pilot.pause(0.01)
                self.app = app
                self.platform = platform
                screen = app.screen
                spinner = screen.query_one(
                    "#activity-spinner", ActivitySpinner
                )
                input_bar = screen.query_one("#input-bar")
                output = screen.query_one("#output")

                await self._submit_now("battery")
                await asyncio.wait_for(
                    platform.started[0].wait(), timeout=1
                )
                platform.release[0].set()
                await self._wait_until(
                    lambda: "Battery: 85%"
                    in "\n".join(line.text for line in output.lines),
                    timeout=1,
                )
                self.assertTrue(screen._slide_in_progress)
                self.assertFalse(spinner.display)

                await self._submit_now("/clear")
                self.assertTrue(screen.has_class("home"))
                self.assertFalse(screen._slide_in_progress)
                self.assertFalse(
                    app.animator.is_being_animated(input_bar, "offset")
                )
                self.assertFalse(spinner.display)
                self.assertFalse(spinner.is_animating)
                self.assertEqual(spinner.running_count, 0)
                self.assertIsNone(spinner._animation_timer)
                self.assertEqual(input_bar.offset, (0, 0))
                await asyncio.sleep(0.05)
                self.assertFalse(spinner.display)
                self.assertFalse(spinner.is_animating)

    async def test_resize_while_animating_40_and_56(self) -> None:
        cycle_patch, seconds_patch, interval_patch = (
            self._fast_spinner()
        )
        with cycle_patch, seconds_patch, interval_patch:
            async with self.app.run_test(size=(40, 20)) as pilot:
                await pilot.pause(0.01)
                screen = self.app.screen
                spinner = screen.query_one(
                    "#activity-spinner", ActivitySpinner
                )
                await self._submit_now("/help")
                await pilot.wait_for_animation()
                await self._submit_now("battery")
                await asyncio.wait_for(
                    self.platform.started[0].wait(), timeout=1
                )
                await self._wait_until(lambda: spinner.display)
                await self._wait_until(lambda: spinner.region.width > 0)
                input_bar = screen.query_one("#input-bar")
                self.assertEqual(
                    spinner.region.width, input_bar.content_region.width
                )

                for cols in (56, 40):
                    await pilot.resize_terminal(cols, 20)
                    await pilot.pause(0.01)
                    self.assertEqual(input_bar.region.x, 1)
                    self.assertEqual(input_bar.region.width, cols - 2)
                    self.assertEqual(
                        spinner.region.width,
                        input_bar.content_region.width,
                    )
                    self.assertEqual(
                        spinner.region.x, input_bar.content_region.x
                    )
                    self.assertEqual(
                        spinner.region.x, input_bar.region.x + 1
                    )
                    self.assertEqual(
                        spinner.region.x + spinner.region.width,
                        input_bar.region.x + input_bar.region.width,
                    )
                    self.assertEqual(
                        spinner.region.y, input_bar.region.y + 2
                    )
                    self.assertEqual(
                        spinner.region.bottom, input_bar.region.bottom
                    )
                    self.assertTrue(spinner.display)
                    self.assertTrue(spinner.is_animating)
                    rendered = spinner.render().plain
                    self.assertLessEqual(len(rendered), cols)
                    self.assertEqual(len(rendered), spinner.region.width)
                    input_widget = screen.query_one("#command-input", Input)
                    self.assertTrue(input_widget.has_focus)

                self.platform.release[0].set()
                await self._wait_until(lambda: not spinner.display)


if __name__ == "__main__":
    unittest.main()
