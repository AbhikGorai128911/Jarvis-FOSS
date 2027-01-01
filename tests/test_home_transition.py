"""Headless tests for the home-screen Enter transition, status bar, and orb."""

import asyncio
import time
import unittest
from unittest.mock import patch

from textual.events import Key
from textual.geometry import Offset
from textual.widgets import Input

from jarvis_foss.core.models import BatteryInfo
from jarvis_foss.tui.app import JarvisApp
from jarvis_foss.tui.screens import (
    HOME_SLIDE_DURATION,
    HOME_SLIDE_POSITIONS,
    HOME_SLIDE_STEPS,
    ORB_FLY_DURATION,
    ORB_PLAY_DURATION,
    ORB_SHRINK_DURATION,
    ORB_SHRINK_FRAMES,
    ORB_SHRINK_STEPS,
    ORB_STEP_INTERVAL,
)
from jarvis_foss.tui.widgets import (
    ORB_FRAME_INTERVAL,
    Orb,
    OutputLog,
    STATUS_BAR_HEIGHT,
    STATUS_TITLE,
    StatusBar,
)
from tests.fake_platform import FakePlatform


def output_text(output: OutputLog) -> str:
    return "\n".join(line.text for line in output.lines)


async def wait_until(predicate, timeout: float = 3.0) -> None:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while not predicate():
        if loop.time() >= deadline:
            raise AssertionError("Timed out waiting for condition")
        await asyncio.sleep(0.01)


def strip_style_at(strip, x: int):
    """Return the Rich style covering cell ``x`` in a Textual Strip."""
    from rich.cells import cell_len

    position = 0
    for text, style, control in strip:
        if control:
            continue
        for char in text:
            width = cell_len(char)
            if width == 0:
                continue
            if position <= x < position + width:
                return style
            position += width
    return None


class SlowPlatform(FakePlatform):
    """FakePlatform whose battery command waits until released."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.battery_started = asyncio.Event()
        self.battery_release = asyncio.Event()

    async def get_battery(self):
        self.battery_started.set()
        await self.battery_release.wait()
        return await super().get_battery()


def fast_orb_patches(
    play: float = 0.18, fly: float = 0.09, shrink: float = 0.16
):
    return (
        patch("jarvis_foss.tui.screens.ORB_PLAY_DURATION", play),
        patch("jarvis_foss.tui.screens.ORB_FLY_DURATION", fly),
        patch("jarvis_foss.tui.screens.ORB_SHRINK_DURATION", shrink),
    )


class TestHomeTransition(unittest.IsolatedAsyncioTestCase):
    def _submit_now(self, app: JarvisApp, text: str) -> None:
        """Trigger the submit handler without pilot.press waiting out the slide."""
        input_widget = app.screen.query_one("#command-input", Input)
        input_widget.value = text
        input_widget.focus()
        app.screen.on_input_submitted(Input.Submitted(input_widget, text))

    def _assert_no_vertical_overlap(self, widgets) -> None:
        regions = [(w.id, w.region) for w in widgets]
        for i in range(len(regions)):
            id_a, a = regions[i]
            for j in range(i + 1, len(regions)):
                id_b, b = regions[j]
                self.assertFalse(
                    a.overlaps(b),
                    f"Widgets {id_a} ({a}) and {id_b} ({b}) overlap",
                )

    def test_named_transition_durations_and_frame_rate(self) -> None:
        self.assertGreaterEqual(HOME_SLIDE_DURATION, 0.2)
        self.assertLessEqual(HOME_SLIDE_DURATION, 0.3)
        self.assertGreaterEqual(HOME_SLIDE_STEPS, 5)
        self.assertGreaterEqual(HOME_SLIDE_POSITIONS, 5)
        self.assertGreaterEqual(ORB_SHRINK_DURATION, 0.35)
        self.assertLessEqual(ORB_SHRINK_DURATION, 0.5)
        self.assertGreaterEqual(ORB_SHRINK_FRAMES, 8)
        self.assertEqual(ORB_SHRINK_FRAMES, ORB_SHRINK_STEPS + 1)
        self.assertEqual(ORB_PLAY_DURATION, 1.0)
        self.assertEqual(ORB_FLY_DURATION, 0.4)
        self.assertGreaterEqual(ORB_STEP_INTERVAL, 0.05)
        self.assertGreaterEqual(ORB_FRAME_INTERVAL, 0.05)

    def test_app_keeps_textual_default_animator_frame_rate(self) -> None:
        app = JarvisApp(platform=FakePlatform())
        interval = app.animator._timer._interval
        self.assertLessEqual(
            interval,
            1 / 60 + 1e-9,
            "JarvisApp must not lower Textual's animator frame rate",
        )

    async def test_enter_hides_hero_shows_bar_same_frame_and_slides(self):
        for cols in (40, 56):
            with self.subTest(cols=cols):
                platform = SlowPlatform(
                    battery=BatteryInfo(
                        percentage=85, status="CHARGING", temperature=32.5
                    )
                )
                app = JarvisApp(platform=platform)
                play_patch, fly_patch, shrink_patch = fast_orb_patches(0.25, 0.12)
                with patch(
                    "jarvis_foss.tui.screens.HOME_SLIDE_DURATION", 1.2
                ), play_patch, fly_patch, shrink_patch:
                    async with app.run_test(size=(cols, 20)) as pilot:
                        await pilot.pause()
                        screen = app.screen
                        input_bar = screen.query_one("#input-bar")
                        hints = screen.query_one("#key-hints")
                        output = screen.query_one("#output")
                        bar = screen.query_one("#status-bar", StatusBar)
                        orb = screen.query_one("#orb", Orb)
                        command_input = screen.query_one(
                            "#command-input", Input
                        )
                        home_input_y = input_bar.region.y
                        home_hints_y = hints.region.y
                        home_input_x = input_bar.region.x
                        home_input_width = input_bar.region.width
                        home_hints_x = hints.region.x
                        home_hints_width = hints.region.width
                        home_text_x = command_input.region.x
                        home_text_width = command_input.region.width
                        self.assertEqual(home_input_x, 1)
                        self.assertEqual(home_input_width, cols - 2)
                        self.assertEqual(
                            command_input.region.x, home_input_x + 2
                        )

                        # Status bar and orb are hidden on the home screen.
                        self.assertTrue(screen.has_class("home"))
                        self.assertFalse(bar.display)
                        self.assertFalse(orb.display)

                        self._submit_now(app, "battery")
                        # Same frame: banner is gone, bar is shown with the
                        # clock visible, wordmark still hidden.
                        self.assertFalse(screen.has_class("home"))
                        self.assertTrue(bar.display)
                        self.assertEqual(bar.reveal, "hidden")
                        self.assertTrue(orb.display)
                        self.assertEqual(
                            screen.query_one("#home-hero").display, False
                        )
                        # The slide starts at the home position, keeps width.
                        self.assertEqual(input_bar.region.y, home_input_y)
                        self.assertEqual(hints.region.y, home_hints_y)
                        self.assertEqual(input_bar.region.x, home_input_x)
                        self.assertEqual(
                            input_bar.region.width, home_input_width
                        )
                        self.assertEqual(hints.region.x, home_hints_x)
                        self.assertEqual(hints.region.width, home_hints_width)
                        self.assertEqual(command_input.region.x, home_text_x)
                        self.assertEqual(
                            command_input.region.width, home_text_width
                        )
                        self.assertTrue(
                            app.animator.is_being_animated(input_bar, "offset")
                        )
                        self.assertTrue(
                            app.animator.is_being_animated(hints, "offset")
                        )
                        await pilot.pause(0)

                        # The slow command has not replied yet, but echo is on.
                        self.assertNotIn("Battery", output_text(output))
                        self.assertTrue(output.display)
                        self.assertEqual(output.region.y, STATUS_BAR_HEIGHT)
                        self.assertEqual(output.lines[0].text, "> battery")
                        strips = screen._compositor.render_strips(screen.size)
                        self.assertRegex(strips[0].text, r"\d{2}\.\d{2}")
                        self.assertNotIn(STATUS_TITLE, strips[0].text)

                        # Orb plays at the hero before it starts flying.
                        initial_y = orb.region.y
                        initial_scale = orb.pixel_scale
                        await pilot.pause(0.06)
                        self.assertTrue(orb.display)
                        self.assertEqual(orb.region.y, initial_y)
                        self.assertEqual(orb.pixel_scale, initial_scale)
                        self.assertEqual(bar.reveal, "hidden")

                        # Then it flies to the centre of the status bar,
                        # shrinking and never covering the echo line.
                        seen_ys = {orb.region.y}
                        seen_scales = {round(orb.pixel_scale, 5)}
                        deadline = asyncio.get_running_loop().time() + 3.0
                        while orb.display:
                            if asyncio.get_running_loop().time() >= deadline:
                                self.fail("Timed out waiting for orb flight")
                            seen_ys.add(orb.region.y)
                            seen_scales.add(round(orb.pixel_scale, 5))
                            strips = screen._compositor.render_strips(
                                screen.size
                            )
                            self.assertIn("> battery", strips[1].text)
                            self.assertNotIn(STATUS_TITLE, strips[0].text)
                            self.assertRegex(
                                strips[0].text, r"\d{2}\.\d{2}"
                            )
                            await pilot.pause(0.015)
                        self.assertGreaterEqual(len(seen_scales), 2)
                        final_ys = {
                            orb.region.y,
                            -(orb.canvas_size[1] // 2),
                        }
                        intermediate = {
                            y
                            for y in seen_ys
                            if min(initial_y, min(final_ys))
                            < y
                            < max(initial_y, max(final_ys))
                        }
                        self.assertGreaterEqual(len(intermediate), 1)
                        self.assertFalse(orb.display)
                        self.assertTrue(bar.display)
                        self.assertEqual(bar.reveal, "full")
                        self.assertFalse(
                            screen.query_one("#echo-shield").display
                        )

                        await pilot.pause()
                        strips = screen._compositor.render_strips(screen.size)
                        self.assertIn("> battery", strips[1].text)
                        self.assertIn(STATUS_TITLE, strips[0].text)

                        final_input_y = 20 - 5
                        await asyncio.wait_for(
                            platform.battery_started.wait(), timeout=2
                        )
                        self.assertEqual(output.lines[0].text, "> battery")

                        # Sample until the slide ends: several distinct rows,
                        # no sideways movement.
                        seen_rows = {home_input_y, input_bar.region.y}
                        deadline = asyncio.get_running_loop().time() + 3.0
                        while app.animator.is_being_animated(
                            input_bar, "offset"
                        ) or app.animator.is_being_animated(hints, "offset"):
                            if asyncio.get_running_loop().time() >= deadline:
                                self.fail("Timed out waiting for slide")
                            await pilot.pause(0.03)
                            seen_rows.add(input_bar.region.y)
                            self.assertGreaterEqual(
                                input_bar.region.y, home_input_y
                            )
                            self.assertLessEqual(
                                input_bar.region.y, final_input_y
                            )
                            self.assertEqual(
                                input_bar.region.x, home_input_x
                            )
                            self.assertEqual(
                                input_bar.region.width, home_input_width
                            )
                            self.assertEqual(
                                command_input.region.x, home_text_x
                            )
                        intermediate_rows = {
                            y
                            for y in seen_rows
                            if home_input_y < y < final_input_y
                        }
                        self.assertGreaterEqual(len(intermediate_rows), 1)

                        await pilot.pause()
                        self.assertEqual(input_bar.region.y, final_input_y)
                        self.assertEqual(hints.region.y, 19)
                        self.assertEqual(input_bar.offset, (0, 0))
                        self.assertEqual(hints.offset, (0, 0))

                        platform.battery_release.set()
                        await pilot.pause()

    async def test_slide_reaches_final_during_orb_and_never_moves_up(self):
        """The input bar slides from home to bottom during orb play, well
        before the orb ends, and never moves above its starting row."""
        for cols in (40, 56):
            with self.subTest(cols=cols):
                app = JarvisApp(platform=FakePlatform())
                # Orb plays long enough that we can sample "during" it.
                with patch(
                    "jarvis_foss.tui.screens.ORB_PLAY_DURATION", 2.0
                ), patch(
                    "jarvis_foss.tui.screens.ORB_FLY_DURATION", 0.1
                ), patch(
                    "jarvis_foss.tui.screens.ORB_SHRINK_DURATION", 0.1
                ):
                    async with app.run_test(size=(cols, 20)) as pilot:
                        await pilot.pause()
                        screen = app.screen
                        input_bar = screen.query_one("#input-bar")
                        hints = screen.query_one("#key-hints")
                        home_input_y = input_bar.region.y
                        final_input_y = 20 - 5

                        self._submit_now(app, "battery")

                        # Slide is in progress.
                        self.assertTrue(
                            app.animator.is_being_animated(
                                input_bar, "offset"
                            )
                        )

                        # Sample during the slide: never above start row,
                        # never below final position.
                        seen_rows = {home_input_y}
                        deadline = asyncio.get_running_loop().time() + 3.0
                        while app.animator.is_being_animated(
                            input_bar, "offset"
                        ):
                            if (
                                asyncio.get_running_loop().time()
                                >= deadline
                            ):
                                self.fail("Timed out waiting for slide")
                            await pilot.pause(0.02)
                            seen_rows.add(input_bar.region.y)
                            self.assertGreaterEqual(
                                input_bar.region.y, home_input_y
                            )
                            self.assertLessEqual(
                                input_bar.region.y, final_input_y
                            )

                        # Slide ended: wait for the final layout refresh,
                        # then check the box at its final position.
                        await wait_until(
                            lambda: (
                                input_bar.region.y == final_input_y
                                and input_bar.offset == (0, 0)
                                and hints.offset == (0, 0)
                            ),
                            timeout=1.0,
                        )
                        self.assertEqual(input_bar.region.y, final_input_y)
                        self.assertEqual(input_bar.offset, (0, 0))
                        self.assertEqual(hints.offset, (0, 0))

                        # Box reached final position well before orb ends.
                        self.assertTrue(
                            screen.query_one("#orb", Orb).display
                        )

                        # The box slid down (at least one intermediate row).
                        self.assertGreaterEqual(len(seen_rows), 2)

    async def test_box_stays_docked_during_after_orb_clear_and_second_command(
        self,
    ):
        """During and after the orb the box/hints stay docked at the bottom
        with zero offset; the same after /clear and a second command."""
        for cols in (40, 56):
            with self.subTest(cols=cols):
                app = JarvisApp(platform=FakePlatform())
                play_patch, fly_patch, shrink_patch = fast_orb_patches(
                    0.6, 0.1, 0.1
                )
                with play_patch, fly_patch, shrink_patch:
                    async with app.run_test(size=(cols, 20)) as pilot:
                        await pilot.pause()
                        screen = app.screen
                        input_bar = screen.query_one("#input-bar")
                        hints = screen.query_one("#key-hints")
                        orb = screen.query_one("#orb", Orb)
                        home_input_y = input_bar.region.y
                        final_input_y = 20 - 5

                        async def assert_docked() -> None:
                            self.assertEqual(input_bar.region.y, final_input_y)
                            self.assertEqual(hints.region.y, 19)
                            self.assertEqual(input_bar.offset, (0, 0))
                            self.assertEqual(hints.offset, (0, 0))
                            self.assertGreaterEqual(input_bar.region.y, 0)
                            self.assertLessEqual(input_bar.region.bottom, 20)
                            self.assertGreaterEqual(hints.region.y, 0)
                            self.assertLessEqual(hints.region.bottom, 20)

                        self._submit_now(app, "battery")
                        await wait_until(
                            lambda: not screen._slide_in_progress,
                            timeout=2.0,
                        )
                        # Still during the orb: docked fully on screen.
                        self.assertTrue(orb.display)
                        await assert_docked()

                        # After the orb ends: still exactly there.
                        await wait_until(
                            lambda: not orb.display, timeout=2.0
                        )
                        await pilot.pause()
                        await assert_docked()

                        # /clear resets offsets to zero and returns home.
                        self._submit_now(app, "/clear")
                        await pilot.pause()
                        self.assertTrue(screen.has_class("home"))
                        self.assertEqual(input_bar.offset, (0, 0))
                        self.assertEqual(hints.offset, (0, 0))
                        await wait_until(
                            lambda: input_bar.region.y == home_input_y,
                            timeout=2.0,
                        )

                        # A second command behaves the same way.
                        self._submit_now(app, "battery")
                        await wait_until(
                            lambda: not screen._slide_in_progress,
                            timeout=2.0,
                        )
                        self.assertTrue(orb.display)
                        await assert_docked()
                        await wait_until(
                            lambda: not orb.display, timeout=2.0
                        )
                        await pilot.pause()
                        await assert_docked()

    async def test_resize_resets_slide_offsets_to_zero(self):
        app = JarvisApp(platform=FakePlatform())
        play_patch, fly_patch, shrink_patch = fast_orb_patches(0.6, 0.1, 0.1)
        with patch(
            "jarvis_foss.tui.screens.HOME_SLIDE_DURATION", 1.0
        ), play_patch, fly_patch, shrink_patch:
            async with app.run_test(size=(40, 20)) as pilot:
                await pilot.pause()
                screen = app.screen
                input_bar = screen.query_one("#input-bar")
                hints = screen.query_one("#key-hints")
                self._submit_now(app, "battery")
                await pilot.pause(0.05)
                self.assertTrue(
                    app.animator.is_being_animated(input_bar, "offset")
                )
                await pilot.resize_terminal(56, 20)
                await pilot.pause()
                self.assertEqual(input_bar.offset, (0, 0))
                self.assertEqual(hints.offset, (0, 0))
                self.assertFalse(
                    app.animator.is_being_animated(input_bar, "offset")
                )
                self.assertFalse(screen._slide_in_progress)
                await pilot.pause()
                self.assertEqual(input_bar.region.y, 15)
                self.assertEqual(hints.region.y, 19)
                self.assertLessEqual(input_bar.region.bottom, 20)
                self.assertLessEqual(hints.region.bottom, 20)

    async def test_orb_never_covers_echo_and_reply_not_delayed(self):
        for cols in (40, 56):
            with self.subTest(cols=cols):
                app = JarvisApp(platform=FakePlatform())
                play_patch, fly_patch, shrink_patch = fast_orb_patches(0.35, 0.12)
                with play_patch, fly_patch, shrink_patch:
                    async with app.run_test(size=(cols, 20)) as pilot:
                        await pilot.pause()
                        screen = app.screen
                        output = screen.query_one("#output", OutputLog)
                        self._submit_now(app, "battery")
                        await wait_until(
                            lambda: "Battery:" in output_text(output),
                            timeout=1.0,
                        )
                        # Reply is in the log while the orb is still playing.
                        self.assertTrue(
                            screen.query_one("#orb", Orb).display
                        )
                        await pilot.pause(0.03)
                        strips = screen._compositor.render_strips(screen.size)
                        self.assertIn("> battery", strips[1].text)
                        await wait_until(
                            lambda: not screen.query_one("#orb", Orb).display,
                            timeout=2.0,
                        )
                        await pilot.pause()
                        lines = output_text(output).splitlines()
                        self.assertEqual(lines[0], "> battery")
                        self.assertTrue(lines[1].startswith("Battery: 50%"))

    async def test_clear_mid_orb_animation_returns_home_instantly(self):
        for cols in (40, 56):
            with self.subTest(cols=cols):
                platform = SlowPlatform(
                    battery=BatteryInfo(
                        percentage=85, status="CHARGING", temperature=32.5
                    )
                )
                app = JarvisApp(platform=platform)
                play_patch, fly_patch, shrink_patch = fast_orb_patches(0.6, 0.2)
                with patch(
                    "jarvis_foss.tui.screens.HOME_SLIDE_DURATION", 1.0
                ), play_patch, fly_patch, shrink_patch:
                    async with app.run_test(size=(cols, 20)) as pilot:
                        await pilot.pause()
                        screen = app.screen
                        input_bar = screen.query_one("#input-bar")
                        hints = screen.query_one("#key-hints")
                        home_input_y = input_bar.region.y
                        home_hints_y = hints.region.y
                        self._submit_now(app, "battery")
                        await pilot.pause(0.05)
                        self.assertTrue(
                            screen.query_one("#orb", Orb).display
                        )
                        self.assertTrue(screen.query_one("#status-bar").display)

                        self._submit_now(app, "/clear")
                        await pilot.pause()

                        # Home instantly: big banner back, no bar, no orb.
                        self.assertTrue(screen.has_class("home"))
                        self.assertFalse(
                            screen.query_one("#orb", Orb).display
                        )
                        bar = screen.query_one("#status-bar", StatusBar)
                        self.assertFalse(bar.display)
                        self.assertEqual(bar.reveal, "hidden")
                        self.assertEqual(input_bar.offset, (0, 0))
                        self.assertFalse(
                            app.animator.is_being_animated(
                                input_bar, "offset"
                            )
                        )
                        await pilot.pause(0)
                        self.assertEqual(input_bar.region.y, home_input_y)
                        self.assertEqual(hints.region.y, home_hints_y)
                        self.assertEqual(
                            output_text(screen.query_one("#output")), ""
                        )

    async def test_bash_round_trip_keeps_bar_and_no_stuck_orb(self):
        for cols in (40, 56):
            with self.subTest(cols=cols):
                app = JarvisApp(platform=FakePlatform())
                play_patch, fly_patch, shrink_patch = fast_orb_patches(0.18, 0.09)
                with play_patch, fly_patch, shrink_patch:
                    async with app.run_test(size=(cols, 20)) as pilot:
                        await pilot.pause()
                        screen = app.screen
                        self._submit_now(app, "battery")
                        await wait_until(
                            lambda: screen.query_one(
                                "#status-bar", StatusBar
                            ).reveal
                            == "full",
                            timeout=2.0,
                        )
                        await pilot.pause()
                        bar = screen.query_one("#status-bar", StatusBar)
                        orb = screen.query_one("#orb", Orb)
                        self.assertTrue(bar.display)
                        self.assertEqual(bar.reveal, "full")
                        self.assertFalse(orb.display)

                        # Leave for /bash after the transition, then come
                        # back: no stuck orb, no half-built bar.
                        self._submit_now(app, "/bash")
                        from jarvis_foss.tui.bash_screen import BashScreen

                        await wait_until(
                            lambda: isinstance(app.screen, BashScreen),
                            timeout=2.0,
                        )
                        app.post_message(Key("ctrl+d", "d"))
                        await wait_until(
                            lambda: not isinstance(app.screen, BashScreen),
                            timeout=2.0,
                        )
                        await pilot.pause()
                        screen = app.screen
                        bar = screen.query_one("#status-bar", StatusBar)
                        orb = screen.query_one("#orb", Orb)
                        self.assertTrue(bar.display)
                        self.assertEqual(bar.reveal, "full")
                        self.assertFalse(orb.display)

    async def test_bash_during_orb_animation_suspends_cleanly(self):
        app = JarvisApp(platform=FakePlatform())
        play_patch, fly_patch, shrink_patch = fast_orb_patches(0.5, 0.2)
        with play_patch, fly_patch, shrink_patch:
            async with app.run_test(size=(40, 20)) as pilot:
                await pilot.pause()
                screen = app.screen
                self._submit_now(app, "battery")
                await pilot.pause(0.05)
                self.assertTrue(screen.query_one("#orb", Orb).display)
                self._submit_now(app, "/bash")
                from jarvis_foss.tui.bash_screen import BashScreen

                await wait_until(
                    lambda: isinstance(app.screen, BashScreen), timeout=2.0
                )
                self.assertFalse(screen.query_one("#orb", Orb).display)
                self.assertEqual(
                    screen.query_one("#status-bar", StatusBar).reveal, "full"
                )
                app.post_message(Key("ctrl+d", "d"))
                await wait_until(
                    lambda: not isinstance(app.screen, BashScreen), timeout=2.0
                )
                await pilot.pause()
                screen = app.screen
                self.assertFalse(screen.query_one("#orb", Orb).display)
                self.assertEqual(
                    screen.query_one("#status-bar", StatusBar).reveal, "full"
                )

    async def test_reply_sits_under_single_echo_40_and_56(self):
        for cols in (40, 56):
            with self.subTest(cols=cols):
                platform = SlowPlatform(
                    battery=BatteryInfo(
                        percentage=85, status="CHARGING", temperature=32.5
                    )
                )
                app = JarvisApp(platform=platform)
                play_patch, fly_patch, shrink_patch = fast_orb_patches(0.12, 0.06)
                with play_patch, fly_patch, shrink_patch:
                    async with app.run_test(size=(cols, 20)) as pilot:
                        await pilot.pause()
                        self._submit_now(app, "battery")
                        platform.battery_release.set()
                        output = app.screen.query_one("#output", OutputLog)
                        await wait_until(
                            lambda: "Battery: 85%" in output_text(output),
                            timeout=2.0,
                        )
                        await wait_until(
                            lambda: not app.screen.query_one(
                                "#orb", Orb
                            ).display,
                            timeout=2.0,
                        )
                        lines = output_text(output).splitlines()
                        self.assertEqual(lines.count("> battery"), 1)
                        echo_index = lines.index("> battery")
                        reply_index = next(
                            i
                            for i, line in enumerate(lines)
                            if line.startswith("Battery: 85%")
                        )
                        self.assertEqual(reply_index, echo_index + 1)

    async def test_late_reply_reprints_echo_and_input_works_while_busy(
        self,
    ):
        for cols in (40, 56):
            with self.subTest(cols=cols):
                platform = SlowPlatform(
                    battery=BatteryInfo(
                        percentage=85, status="CHARGING", temperature=32.5
                    )
                )
                app = JarvisApp(platform=platform)
                play_patch, fly_patch, shrink_patch = fast_orb_patches(0.15, 0.08)
                with play_patch, fly_patch, shrink_patch:
                    async with app.run_test(size=(cols, 20)) as pilot:
                        await pilot.pause()
                        screen = app.screen
                        input_widget = screen.query_one("#command-input")

                        self._submit_now(app, "battery")
                        await asyncio.wait_for(
                            platform.battery_started.wait(), timeout=2
                        )

                        # Input remains focused and usable while the first
                        # command runs and while its slide is in progress.
                        self.assertTrue(input_widget.has_focus)
                        self.assertTrue(
                            app.animator.is_being_animated(
                                screen.query_one("#input-bar"), "offset"
                            )
                        )
                        self._submit_now(app, "torch on")
                        output = screen.query_one("#output", OutputLog)
                        await wait_until(
                            lambda: "Torch turned ON" in output_text(output),
                            timeout=2.0,
                        )

                        text = output_text(output)
                        self.assertIn("> torch on", text)
                        self.assertIn("Torch turned ON", text)
                        self.assertNotIn("Battery: 85%", text)
                        self.assertEqual(platform.torch_calls, [True])
                        self.assertTrue(input_widget.has_focus)

                        platform.battery_release.set()
                        await wait_until(
                            lambda: "Battery: 85%" in output_text(output),
                            timeout=2.0,
                        )

                        lines = output_text(output).splitlines()
                        self.assertEqual(lines.count("> battery"), 2)
                        self.assertEqual(lines.count("> torch on"), 1)
                        reply_index = next(
                            i
                            for i, line in enumerate(lines)
                            if line.startswith("Battery: 85%")
                        )
                        last_echo_index = max(
                            i
                            for i, line in enumerate(lines)
                            if line == "> battery"
                        )
                        self.assertEqual(last_echo_index + 1, reply_index)

    async def test_slash_slides_only_when_leaving_home_and_clear_is_instant(
        self,
    ):
        for cols in (40, 56):
            with self.subTest(cols=cols):
                app = JarvisApp(platform=FakePlatform())
                play_patch, fly_patch, shrink_patch = fast_orb_patches(0.2, 0.1)
                with play_patch, fly_patch, shrink_patch:
                    async with app.run_test(size=(cols, 20)) as pilot:
                        await pilot.pause()
                        screen = app.screen
                        input_bar = screen.query_one("#input-bar")
                        hints = screen.query_one("#key-hints")
                        output = screen.query_one("#output")
                        bar = screen.query_one("#status-bar", StatusBar)
                        orb = screen.query_one("#orb", Orb)
                        home_input_y = input_bar.region.y
                        home_hints_y = hints.region.y

                        self._submit_now(app, "/help")
                        # Slash commands use the same bar + orb sequence.
                        self.assertTrue(bar.display)
                        self.assertEqual(bar.reveal, "hidden")
                        self.assertTrue(orb.display)
                        self.assertEqual(input_bar.region.y, home_input_y)
                        self.assertTrue(
                            app.animator.is_being_animated(input_bar, "offset")
                        )
                        await pilot.pause(0.05)
                        self.assertEqual(output.lines[0].text, "> /help")
                        await wait_until(
                            lambda: bar.reveal == "full" and not orb.display,
                            timeout=2.0,
                        )
                        await pilot.wait_for_animation()
                        await pilot.pause()
                        self.assertEqual(input_bar.region.y, 20 - 5)
                        self.assertEqual(hints.region.y, 19)

                        # Already away from home: another slash command must
                        # not replay the slide or the orb.
                        self._submit_now(app, "/debug")
                        await pilot.pause()
                        self.assertFalse(orb.display)
                        self.assertEqual(bar.reveal, "full")
                        self.assertFalse(
                            app.animator.is_being_animated(input_bar, "offset")
                        )
                        self.assertEqual(input_bar.region.y, 20 - 5)
                        self.assertEqual(hints.region.y, 19)

                        # /clear from away returns home immediately, no slide.
                        self._submit_now(app, "/clear")
                        self.assertTrue(screen.has_class("home"))
                        self.assertEqual(input_bar.offset, (0, 0))
                        self.assertFalse(
                            app.animator.is_being_animated(input_bar, "offset")
                        )
                        await pilot.pause(0)
                        self.assertEqual(input_bar.region.y, home_input_y)
                        self.assertEqual(hints.region.y, home_hints_y)
                        self.assertNotIn("/help", output_text(output))

                        # /clear during a slide cancels it and resets instantly.
                        self._submit_now(app, "/help")
                        self.assertTrue(
                            app.animator.is_being_animated(input_bar, "offset")
                        )
                        self._submit_now(app, "/clear")
                        self.assertTrue(screen.has_class("home"))
                        self.assertEqual(input_bar.offset, (0, 0))
                        self.assertEqual(hints.offset, (0, 0))
                        self.assertFalse(
                            app.animator.is_being_animated(input_bar, "offset")
                        )
                        await pilot.pause(0)
                        self.assertEqual(input_bar.region.y, home_input_y)
                        self.assertEqual(hints.region.y, home_hints_y)

    async def test_geometry_after_command_resize_and_keyboard_40_and_56(self):
        for cols in (40, 56):
            with self.subTest(cols=cols):
                app = JarvisApp(platform=FakePlatform())
                play_patch, fly_patch, shrink_patch = fast_orb_patches(0.12, 0.06)
                with play_patch, fly_patch, shrink_patch:
                    async with app.run_test(size=(cols, 20)) as pilot:
                        await pilot.pause()
                        self._submit_now(app, "/help")
                        screen = app.screen
                        await wait_until(
                            lambda: not screen.query_one("#orb", Orb).display,
                            timeout=2.0,
                        )
                        await pilot.wait_for_animation()
                        await pilot.pause()

                        output = screen.query_one("#output")
                        input_bar = screen.query_one("#input-bar")
                        hints = screen.query_one("#key-hints")
                        bar = screen.query_one("#status-bar", StatusBar)
                        self.assertEqual(bar.region.height, 1)
                        self.assertEqual(output.region.y, 1)
                        self._assert_no_vertical_overlap(
                            [output, input_bar, hints]
                        )
                        self.assertEqual(input_bar.region.y, 15)
                        self.assertEqual(hints.region.y, 19)
                        self.assertEqual(input_bar.region.x, 1)
                        self.assertEqual(input_bar.region.width, cols - 2)
                        self.assertEqual(hints.region.x, 1)
                        self.assertEqual(hints.region.width, cols - 2)

                        new_cols = 56 if cols == 40 else 40
                        await pilot.resize_terminal(new_cols, 20)
                        await pilot.pause()

                        self.assertEqual(output.region.y, 1)
                        self.assertEqual(output.region.x, 1)
                        self.assertEqual(output.region.width, new_cols - 2)
                        self.assertEqual(input_bar.region.y, 15)
                        self.assertEqual(input_bar.region.x, 1)
                        self.assertEqual(input_bar.region.width, new_cols - 2)
                        self.assertEqual(hints.region.y, 19)
                        self.assertEqual(hints.region.x, 1)
                        self.assertEqual(hints.region.width, new_cols - 2)
                        self._assert_no_vertical_overlap(
                            [output, input_bar, hints]
                        )

                        # Simulate a keyboard opening (short screen) and
                        # closing again.
                        await pilot.resize_terminal(new_cols, 12)
                        await pilot.pause()
                        self.assertEqual(output.region.y, 1)
                        self.assertEqual(input_bar.region.bottom, 10)
                        self.assertEqual(hints.region.y, 11)
                        self.assertLessEqual(hints.region.bottom, 12)
                        self._assert_no_vertical_overlap(
                            [output, input_bar, hints]
                        )
                        await pilot.resize_terminal(new_cols, 20)
                        await pilot.pause()
                        self.assertEqual(output.region.y, 1)
                        self.assertEqual(input_bar.region.y, 15)
                        self.assertEqual(hints.region.y, 19)
                        self._assert_no_vertical_overlap(
                            [output, input_bar, hints]
                        )
                        strips = screen._compositor.render_strips(screen.size)
                        for strip in strips:
                            self.assertLessEqual(len(strip.text), new_cols)
                            self.assertNotIn("CPU", strip.text)
                            self.assertNotIn("RAM", strip.text)

    async def test_banner_pixels_shrink_into_orb_over_distinct_frames(self):
        for cols in (40, 56):
            with self.subTest(cols=cols):
                app = JarvisApp(platform=FakePlatform())
                with patch(
                    "jarvis_foss.tui.screens.ORB_PLAY_DURATION", 0.06
                ), patch("jarvis_foss.tui.screens.ORB_FLY_DURATION", 0.04):
                    async with app.run_test(size=(cols, 20)) as pilot:
                        await pilot.pause()
                        screen = app.screen
                        orb = screen.query_one("#orb", Orb)
                        self._submit_now(app, "/help")
                        self.assertTrue(orb.display)
                        self.assertTrue(orb.is_shrinking)

                        shrink_frames: list[str] = []
                        widths: list[int] = []
                        heights: list[int] = []

                        def record_shrink_frame() -> None:
                            text = orb.render().plain
                            shrink_frames.append(text)
                            lines = text.splitlines()
                            used = [
                                (y, x)
                                for y, line in enumerate(lines)
                                for x, ch in enumerate(line)
                                if ch != " "
                            ]
                            if used:
                                ys = [y for y, _x in used]
                                xs = [x for _y, x in used]
                                widths.append(max(xs) - min(xs) + 1)
                                heights.append(max(ys) - min(ys) + 1)

                        record_shrink_frame()
                        first_frame = shrink_frames[0]
                        original_progress = orb.set_shrink_progress

                        def record_progress(progress: float) -> None:
                            original_progress(progress)
                            record_shrink_frame()

                        orb.set_shrink_progress = record_progress
                        deadline = asyncio.get_running_loop().time() + 2.0
                        while orb.display and orb.is_shrinking:
                            if asyncio.get_running_loop().time() >= deadline:
                                self.fail("Timed out waiting for banner shrink")
                            await pilot.pause(0.01)
                        self.assertGreaterEqual(
                            len(set(shrink_frames)), ORB_SHRINK_FRAMES - 1
                        )
                        expected_width = 11 if cols == 40 else 45
                        self.assertEqual(widths[0], expected_width)
                        self.assertLess(min(widths), widths[0])
                        if cols == 56:
                            self.assertEqual(heights[0], 3)
                            self.assertLess(min(heights), heights[0])
                        if cols == 40:
                            self.assertIn("JARVIS-FOSS", first_frame)
                        # Every shrink frame keeps visible pixels in the
                        # middle of the banner/orb area.
                        for frame in shrink_frames:
                            lines = frame.splitlines()
                            if not lines:
                                self.fail("Empty shrink frame")
                            middle = len(lines) // 2
                            middle_rows = lines[
                                max(0, middle - 1) : middle + 2
                            ]
                            self.assertTrue(
                                any(line.strip() for line in middle_rows),
                                "Empty screen centre",
                            )
                            for line in middle_rows:
                                third = max(1, len(line) // 3)
                                band = line[third : len(line) - third]
                                if band.strip():
                                    break
                            else:
                                self.fail("Empty screen centre band")

                        # Then the chosen orb animation plays and flies.
                        await wait_until(
                            lambda: not orb.display
                            and screen.query_one(
                                "#status-bar", StatusBar
                            ).reveal
                            == "full",
                            timeout=2.0,
                        )

    async def test_slow_redraws_keep_slide_positions_and_shrink_shapes(
        self,
    ):
        """Slow repaints must not skip slide positions or shrink shapes."""
        app = JarvisApp(platform=FakePlatform())
        play_patch, fly_patch, shrink_patch = fast_orb_patches(
            0.08, 0.05, 0.1
        )
        with play_patch, fly_patch, shrink_patch:
            async with app.run_test(size=(40, 20)) as pilot:
                await pilot.pause()
                screen = app.screen
                input_bar = screen.query_one("#input-bar")
                orb = screen.query_one("#orb", Orb)
                original_refresh = screen._compositor_refresh
                seen_rows: list[int] = []
                shrink_shapes: list[str] = []

                def slow_refresh() -> None:
                    # Simulate a phone paint that takes longer than one
                    # nominal animation step.
                    time.sleep(0.09)
                    original_refresh()
                    seen_rows.append(input_bar.region.y)
                    if orb.display and orb.is_shrinking:
                        shrink_shapes.append(orb.render().plain)

                screen._compositor_refresh = slow_refresh
                self._submit_now(app, "battery")
                await wait_until(lambda: not orb.display, timeout=5.0)
                await pilot.pause(0)
                self.assertGreaterEqual(
                    len(set(seen_rows)), 5, "slide skipped positions"
                )
                self.assertGreaterEqual(
                    len(set(shrink_shapes)),
                    8,
                    "banner shrink skipped shapes",
                )

    async def test_unlit_orb_shows_reply_text_and_half_cell_background(self):
        app = JarvisApp(platform=FakePlatform())
        play_patch, fly_patch, shrink_patch = fast_orb_patches(
            0.06, 0.04, 0.08
        )
        with play_patch, fly_patch, shrink_patch:
            async with app.run_test(size=(40, 20)) as pilot:
                await pilot.pause()
                screen = app.screen
                orb = screen.query_one("#orb", Orb)
                self._submit_now(app, "/help")
                await wait_until(
                    lambda: not orb.display
                    and screen.query_one("#status-bar", StatusBar).reveal
                    == "full",
                    timeout=2.0,
                )
                await pilot.pause()
                baseline = [
                    strip.text
                    for strip in screen._compositor.render_strips(screen.size)
                ]
                baseline_strips = screen._compositor.render_strips(screen.size)

                orb.show("Breathe", 2.0, 30, 10)
                screen._place_orb_center(orb, 20, 6, 30, 10)
                await pilot.pause()
                grid = orb._current_draw_grid()
                region = orb.region
                under_cell = None
                for local_y, row in enumerate(grid):
                    for local_x, cell in enumerate(row):
                        if cell is not None:
                            continue
                        sy = region.y + local_y
                        sx = region.x + local_x
                        if not (0 <= sy < len(baseline)):
                            continue
                        if 0 <= sx < len(baseline[sy]):
                            if baseline[sy][sx] not in (" ", ""):
                                under_cell = (sx, sy, baseline[sy][sx])
                                break
                    if under_cell is not None:
                        break
                self.assertIsNotNone(
                    under_cell, "Expected text under an unlit orb cell"
                )
                sx, sy, expected_char = under_cell
                rendered = [
                    strip.text
                    for strip in screen._compositor.render_strips(screen.size)
                ]
                self.assertEqual(rendered[sy][sx], expected_char)

                # A half-lit orb cell must keep the underlying background
                # for its unlit half (never an opaque orb rectangle).
                orb.hide()
                await pilot.pause()
                orb.show("Breathe", 2.0, 30, 10)
                orb._stop_timer()
                grid = orb._current_draw_grid()
                half_cell = None
                for local_y, row in enumerate(grid):
                    for local_x, cell in enumerate(row):
                        if cell is not None and cell[2] is None:
                            half_cell = (local_x, local_y, cell)
                            break
                    if half_cell is not None:
                        break
                self.assertIsNotNone(half_cell)
                local_x, local_y, cell = half_cell
                target_x, target_y = 20, 15  # input bar panel background
                origin = screen.content_region
                orb.offset = Offset(
                    target_x - local_x - origin.x,
                    target_y - local_y - origin.y,
                )
                await pilot.pause()
                strips = screen._compositor.render_strips(screen.size)
                final_style = strip_style_at(strips[target_y], target_x)
                under_strip = baseline_strips[target_y]
                under_style = strip_style_at(under_strip, target_x)
                self.assertIsNotNone(final_style)
                self.assertIsNotNone(under_style)
                self.assertEqual(final_style.bgcolor, under_style.bgcolor)
                self.assertIn(
                    strips[target_y].text[target_x], ("▀", "▄")
                )
                orb.hide()

    async def test_clear_then_command_echo_is_one_line(self):
        for cols in (40, 56):
            with self.subTest(cols=cols):
                app = JarvisApp(platform=FakePlatform())
                play_patch, fly_patch, shrink_patch = fast_orb_patches(
                    0.06, 0.04, 0.08
                )
                with play_patch, fly_patch, shrink_patch:
                    async with app.run_test(size=(cols, 20)) as pilot:
                        await pilot.pause()
                        screen = app.screen
                        output = screen.query_one("#output", OutputLog)
                        orb = screen.query_one("#orb", Orb)
                        self._submit_now(app, "battery")
                        await wait_until(
                            lambda: "Battery:" in output_text(output),
                            timeout=1.0,
                        )
                        await wait_until(
                            lambda: not orb.display, timeout=1.0
                        )
                        await pilot.pause()

                        self._submit_now(app, "/clear")
                        self.assertTrue(screen.has_class("home"))
                        # Let the hidden output receive its zero-size layout.
                        await pilot.pause()
                        await pilot.pause()

                        self._submit_now(app, "battery")
                        await wait_until(
                            lambda: "Battery:" in output_text(output),
                            timeout=1.0,
                        )
                        lines = output_text(output).splitlines()
                        self.assertEqual(lines[0].rstrip(), "> battery")
                        self.assertNotIn(
                            ">", [line.rstrip() for line in lines]
                        )
                        rendered = [
                            strip.text
                            for strip in screen._compositor.render_strips(
                                screen.size
                            )
                        ]
                        self.assertIn("> battery", rendered[1])
                        await wait_until(
                            lambda: not orb.display, timeout=1.5
                        )
                        await pilot.pause()
                        rendered = [
                            strip.text
                            for strip in screen._compositor.render_strips(
                                screen.size
                            )
                        ]
                        self.assertIn("> battery", rendered[1])

    async def test_clear_during_shrink_hold_and_flight_then_command(self):
        phases = ("shrink", "hold", "flight")
        durations = {
            "shrink": (0.30, 0.05, 0.05),
            "hold": (0.06, 0.40, 0.05),
            "flight": (0.06, 0.06, 0.40),
        }
        for phase in phases:
            with self.subTest(phase=phase):
                shrink_d, play_d, fly_d = durations[phase]
                app = JarvisApp(platform=FakePlatform())
                with patch(
                    "jarvis_foss.tui.screens.ORB_SHRINK_DURATION", shrink_d
                ), patch(
                    "jarvis_foss.tui.screens.ORB_PLAY_DURATION", play_d
                ), patch(
                    "jarvis_foss.tui.screens.ORB_FLY_DURATION", fly_d
                ):
                    async with app.run_test(size=(40, 20)) as pilot:
                        await pilot.pause()
                        screen = app.screen
                        orb = screen.query_one("#orb", Orb)
                        output = screen.query_one("#output", OutputLog)
                        self._submit_now(app, "/help")
                        if phase == "shrink":
                            self.assertTrue(orb.is_shrinking)
                            await pilot.pause(0.02)
                            self.assertTrue(orb.display)
                        elif phase == "hold":
                            await wait_until(
                                lambda: orb.display
                                and not orb.is_shrinking,
                                timeout=1.0,
                            )
                        else:
                            full_scale = screen._orb_full_scale
                            await wait_until(
                                lambda: orb.display
                                and not orb.is_shrinking
                                and orb.pixel_scale < full_scale * 0.98,
                                timeout=1.5,
                            )

                        self._submit_now(app, "/clear")
                        await pilot.pause()
                        self.assertTrue(screen.has_class("home"))
                        self.assertFalse(orb.display)
                        self.assertEqual(output_text(output), "")
                        await pilot.pause(0.02)

                        self._submit_now(app, "/debug")
                        await pilot.pause()
                        output_lines = output_text(output).splitlines()
                        self.assertEqual(
                            output_lines[0].rstrip(), "> /debug"
                        )
                        self.assertNotIn(
                            ">",
                            [line.rstrip() for line in output_lines],
                        )
                        await wait_until(
                            lambda: "Debug mode" in output_text(output),
                            timeout=1.0,
                        )
                        lines = output_text(output).splitlines()
                        self.assertEqual(lines[0].rstrip(), "> /debug")
                        await wait_until(
                            lambda: not orb.display
                            and screen.query_one(
                                "#status-bar", StatusBar
                            ).reveal
                            == "full",
                            timeout=1.5,
                        )


if __name__ == "__main__":
    unittest.main()
