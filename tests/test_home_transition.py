"""Headless tests for the home-screen Enter transition and echo ordering."""

import asyncio
import unittest
from unittest.mock import patch

from textual.widgets import Input

from jarvis_foss.core.models import BatteryInfo
from jarvis_foss.tui.app import JarvisApp
from jarvis_foss.tui.screens import HOME_SLIDE_DURATION
from jarvis_foss.tui.widgets import OutputLog
from tests.fake_platform import FakePlatform


def output_text(output: OutputLog) -> str:
    return "\n".join(line.text for line in output.lines)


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


class TestHomeTransition(unittest.IsolatedAsyncioTestCase):
    async def _submit(self, pilot, app: JarvisApp, text: str) -> None:
        input_widget = app.screen.query_one("#command-input")
        input_widget.value = text
        input_widget.focus()
        await pilot.press("enter")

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

    def test_slide_duration_is_visible_but_quick(self) -> None:
        self.assertGreaterEqual(HOME_SLIDE_DURATION, 0.2)
        self.assertLessEqual(HOME_SLIDE_DURATION, 0.3)

    async def test_enter_hides_hero_echoes_top_and_slides_40_and_56(self) -> None:
        for cols in (40, 56):
            with self.subTest(cols=cols):
                platform = SlowPlatform(
                    battery=BatteryInfo(
                        percentage=85, status="CHARGING", temperature=32.5
                    )
                )
                app = JarvisApp(platform=platform)
                with patch("jarvis_foss.tui.screens.HOME_SLIDE_DURATION", 2.0):
                    async with app.run_test(size=(cols, 20)) as pilot:
                        await pilot.pause()
                        screen = app.screen
                        input_bar = screen.query_one("#input-bar")
                        hints = screen.query_one("#key-hints")
                        output = screen.query_one("#output")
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
                        self.assertEqual(home_text_x, home_input_x + 2)

                        self._submit_now(app, "battery")

                        # The slow command has not replied yet, but the home
                        # screen is already gone.
                        self.assertNotIn("Battery", output_text(output))
                        self.assertFalse(screen.has_class("home"))
                        self.assertFalse(
                            screen.query_one("#home-hero").display
                        )
                        self.assertTrue(output.display)

                        # The slide starts at the home position, not at the
                        # bottom, and the box keeps its width and side inset.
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

                        final_input_y = 20 - 5
                        await pilot.pause(0.05)
                        await asyncio.wait_for(
                            platform.battery_started.wait(), timeout=2
                        )
                        self.assertEqual(output.lines[0].text, "> battery")
                        self.assertEqual(output.region.y, 0)
                        strips = screen._compositor.render_strips(screen.size)
                        self.assertIn("> battery", strips[0].text)
                        self.assertNotIn(
                            "JARVIS", "\n".join(s.text for s in strips)
                        )
                        # Strictly between the start and end rows.
                        self.assertGreater(
                            input_bar.region.y, home_input_y
                        )
                        self.assertLess(input_bar.region.y, final_input_y)
                        self.assertEqual(input_bar.region.x, home_input_x)
                        self.assertEqual(
                            input_bar.region.width, home_input_width
                        )

                        # Sample until the slide ends so it must visit several
                        # distinct intermediate rows without moving sideways.
                        seen_rows = {home_input_y, input_bar.region.y}
                        deadline = (
                            asyncio.get_running_loop().time() + 4.0
                        )
                        while app.animator.is_being_animated(
                            input_bar, "offset"
                        ) or app.animator.is_being_animated(hints, "offset"):
                            if asyncio.get_running_loop().time() >= deadline:
                                self.fail("Timed out waiting for slide")
                            await pilot.pause(0.05)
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
                        self.assertGreaterEqual(len(intermediate_rows), 3)

                        await pilot.pause()
                        self.assertEqual(input_bar.region.y, final_input_y)
                        self.assertEqual(hints.region.y, 19)
                        self.assertEqual(input_bar.offset, (0, 0))
                        self.assertEqual(hints.offset, (0, 0))
                        self.assertEqual(input_bar.region.x, home_input_x)
                        self.assertEqual(
                            input_bar.region.width, home_input_width
                        )
                        self.assertEqual(hints.region.x, home_hints_x)
                        self.assertEqual(hints.region.width, home_hints_width)

                        platform.battery_release.set()
                        await pilot.pause()

    async def test_reply_sits_under_single_echo_40_and_56(self) -> None:
        for cols in (40, 56):
            with self.subTest(cols=cols):
                platform = SlowPlatform(
                    battery=BatteryInfo(
                        percentage=85, status="CHARGING", temperature=32.5
                    )
                )
                app = JarvisApp(platform=platform)
                async with app.run_test(size=(cols, 20)) as pilot:
                    await pilot.pause()
                    await self._submit(pilot, app, "battery")
                    platform.battery_release.set()
                    await pilot.pause()
                    await pilot.wait_for_animation()

                    lines = output_text(
                        app.screen.query_one("#output")
                    ).splitlines()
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
    ) -> None:
        for cols in (40, 56):
            with self.subTest(cols=cols):
                platform = SlowPlatform(
                    battery=BatteryInfo(
                        percentage=85, status="CHARGING", temperature=32.5
                    )
                )
                app = JarvisApp(platform=platform)
                async with app.run_test(size=(cols, 20)) as pilot:
                    await pilot.pause()
                    screen = app.screen
                    input_widget = screen.query_one("#command-input")

                    self._submit_now(app, "battery")
                    await asyncio.wait_for(
                        platform.battery_started.wait(), timeout=2
                    )

                    # Input remains focused and usable while the first command
                    # runs and while its slide is still in progress.
                    self.assertTrue(input_widget.has_focus)
                    self.assertTrue(
                        app.animator.is_being_animated(
                            screen.query_one("#input-bar"), "offset"
                        )
                    )
                    self._submit_now(app, "torch on")
                    await pilot.pause()

                    output = screen.query_one("#output")
                    text = output_text(output)
                    self.assertIn("> torch on", text)
                    self.assertIn("Torch turned ON", text)
                    self.assertNotIn("Battery: 85%", text)
                    self.assertEqual(platform.torch_calls, [True])
                    self.assertTrue(input_widget.has_focus)

                    platform.battery_release.set()
                    await pilot.pause()

                    lines = output_text(output).splitlines()
                    self.assertEqual(lines.count("> battery"), 2)
                    self.assertEqual(lines.count("> torch on"), 1)
                    reply_index = next(
                        i
                        for i, line in enumerate(lines)
                        if line.startswith("Battery: 85%")
                    )
                    last_echo_index = max(
                        i for i, line in enumerate(lines) if line == "> battery"
                    )
                    self.assertEqual(last_echo_index + 1, reply_index)

    async def test_slash_slides_only_when_leaving_home_and_clear_is_instant(
        self,
    ) -> None:
        for cols in (40, 56):
            with self.subTest(cols=cols):
                app = JarvisApp(platform=FakePlatform())
                async with app.run_test(size=(cols, 20)) as pilot:
                    await pilot.pause()
                    screen = app.screen
                    input_bar = screen.query_one("#input-bar")
                    hints = screen.query_one("#key-hints")
                    output = screen.query_one("#output")
                    home_input_y = input_bar.region.y
                    home_hints_y = hints.region.y

                    self._submit_now(app, "/help")
                    self.assertEqual(input_bar.region.y, home_input_y)
                    self.assertTrue(
                        app.animator.is_being_animated(input_bar, "offset")
                    )
                    await pilot.pause(0.05)
                    self.assertEqual(output.lines[0].text, "> /help")
                    await pilot.wait_for_animation()
                    await pilot.pause()
                    self.assertEqual(input_bar.region.y, 20 - 5)
                    self.assertEqual(hints.region.y, 19)

                    # Already away from home: another slash command must not
                    # replay the slide from the home position.
                    self._submit_now(app, "/debug")
                    await pilot.pause()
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

    async def test_geometry_after_command_and_resize_40_and_56(self) -> None:
        for cols in (40, 56):
            with self.subTest(cols=cols):
                app = JarvisApp(platform=FakePlatform())
                async with app.run_test(size=(cols, 20)) as pilot:
                    await pilot.pause()
                    await self._submit(pilot, app, "/help")
                    await pilot.wait_for_animation()
                    await pilot.pause()

                    screen = app.screen
                    output = screen.query_one("#output")
                    input_bar = screen.query_one("#input-bar")
                    hints = screen.query_one("#key-hints")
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

                    self.assertEqual(output.region.y, 0)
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
                    strips = screen._compositor.render_strips(screen.size)
                    for strip in strips:
                        self.assertLessEqual(len(strip.text), new_cols)


if __name__ == "__main__":
    unittest.main()
