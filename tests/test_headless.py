"""Headless tests for Jarvis-FOSS TUI using App.run_test at 40x20.

These tests exercise the full Textual app without real hardware, using a
FakePlatform. They must pass before v0.1 is considered done.
"""

import unittest

from jarvis_foss.tui.app import JarvisApp
from jarvis_foss.tui.screens import MainScreen
from jarvis_foss.tui.theme import LOGO_ROWS
from jarvis_foss.tui.widgets import KeyHints, OutputLog
from tests.fake_platform import FakePlatform
from jarvis_foss.core.models import BatteryInfo


def output_text(output: OutputLog) -> str:
    """Return the plain text of a RichLog-based OutputLog."""
    return "\n".join(line.text for line in output.lines)


class TestHeadless(unittest.IsolatedAsyncioTestCase):
    """Headless TUI tests at 40x20 (narrow portrait phone screen)."""

    async def asyncSetUp(self) -> None:
        self.platform = FakePlatform(
            battery=BatteryInfo(percentage=85, status="CHARGING", temperature=32.5)
        )
        self.app = JarvisApp(platform=self.platform)

    async def _run_command(self, pilot, text: str) -> None:
        """Type a command into the focused input and press Enter."""
        screen = self.app.screen
        input_widget = screen.query_one("#command-input")
        input_widget.value = text
        input_widget.focus()
        await pilot.press("enter")
        await pilot.pause()

    async def test_startup_shows_all_widgets(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            screen = self.app.screen
            self.assertIsInstance(screen, MainScreen)
            # removed: Header widget
            # removed: StatusPanel widget
            self.assertIsNotNone(screen.query_one("#output"))
            self.assertIsNotNone(screen.query_one("#command-input"))
            self.assertIsNotNone(screen.query_one(KeyHints))
            # Input should be focused by default
            input_widget = screen.query_one("#command-input")
            self.assertTrue(input_widget.has_focus)

    async def test_help_command(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await self._run_command(pilot, "help")
            screen = self.app.screen
            output = screen.query_one("#output")
            text = output_text(output)
            self.assertIn("Available commands", text)
            self.assertIn("battery", text)
            self.assertIn("torch", text)

    async def test_clear_command(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await self._run_command(pilot, "help")
            screen = self.app.screen
            output = screen.query_one("#output")
            self.assertIn("Available commands", output_text(output))

            await self._run_command(pilot, "clear")
            output = screen.query_one("#output")
            text = output_text(output)
            self.assertNotIn("Available commands", text)

    async def test_battery_command(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await self._run_command(pilot, "battery")
            screen = self.app.screen
            output = screen.query_one("#output")
            self.assertIn("Battery: 85%", output_text(output))

    async def test_torch_on_off(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await self._run_command(pilot, "torch on")
            screen = self.app.screen
            output = screen.query_one("#output")
            self.assertIn("Torch turned ON", output_text(output))
            self.assertEqual(self.platform.torch_calls, [True])

            await self._run_command(pilot, "torch off")
            output = screen.query_one("#output")
            self.assertIn("Torch turned OFF", output_text(output))
            self.assertEqual(self.platform.torch_calls, [True, False])

    async def test_input_stays_usable_after_command(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            screen = self.app.screen
            input_widget = screen.query_one("#command-input")
            await self._run_command(pilot, "help")
            # Input should still be focused and empty after command
            self.assertEqual(input_widget.value, "")
            self.assertTrue(input_widget.has_focus)

            # Can type another command
            await self._run_command(pilot, "battery")
            output = screen.query_one("#output")
            self.assertIn("Battery: 85%", output_text(output))

    async def test_ctrl_q_quits(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await pilot.press("ctrl+q")
            await pilot.pause()
            self.assertFalse(self.app.is_running)

    def _assert_no_vertical_overlap(self, widgets) -> None:
        regions = [(w.id, w.region) for w in widgets]
        for i in range(len(regions)):
            id_a, a = regions[i]
            for j in range(i + 1, len(regions)):
                id_b, b = regions[j]
                overlaps = a.overlaps(b)
                self.assertFalse(
                    overlaps,
                    f"Widgets {id_a} ({a}) and {id_b} ({b}) overlap",
                )

    async def test_home_layout_56_cols_no_wrap_or_overlap(self) -> None:
        async with self.app.run_test(size=(56, 20)) as pilot:
            await pilot.pause()
            screen = self.app.screen
            logo = screen.query_one("#logo")
            version = screen.query_one("#version")
            input_bar = screen.query_one("#input-bar")
            hints = screen.query_one("#key-hints")

            # Exact 3-row logo, no wrapping.
            rendered = logo.render().plain
            self.assertEqual(rendered.splitlines(), list(LOGO_ROWS))
            self.assertEqual(logo.region.height, 3)

            # No visible scrollbar strip.
            output = screen.query_one("#output")
            self.assertEqual(output.styles.scrollbar_size_vertical, 0)
            self.assertEqual(screen.styles.scrollbar_size_vertical, 0)

            # No overlaps, strict top-to-bottom order.
            self._assert_no_vertical_overlap([logo, version, input_bar, hints])
            self.assertLessEqual(logo.region.bottom, version.region.y)
            self.assertLessEqual(version.region.bottom, input_bar.region.y)
            self.assertLessEqual(input_bar.region.bottom, hints.region.y)
            self.assertLessEqual(hints.region.bottom, screen.region.bottom)

            # First command hides logo and shows output; clear brings logo back.
            await self._run_command(pilot, "help")
            self.assertFalse(screen.has_class("home"))
            self.assertTrue(output.display)
            self._assert_no_vertical_overlap([output, input_bar, hints])

            await self._run_command(pilot, "clear")
            self.assertTrue(screen.has_class("home"))
            self.assertEqual(logo.render().plain.splitlines(), list(LOGO_ROWS))

    async def test_home_layout_40_cols_compact_no_wrap_or_overlap(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            screen = self.app.screen
            logo = screen.query_one("#logo")
            version = screen.query_one("#version")
            input_bar = screen.query_one("#input-bar")
            hints = screen.query_one("#key-hints")

            # Below 47 columns: plain one-line JARVIS-FOSS.
            rendered = logo.render().plain
            self.assertEqual(rendered, "JARVIS-FOSS")
            self.assertEqual(logo.region.height, 1)

            # No overlaps, fits within 40x20.
            self._assert_no_vertical_overlap([logo, version, input_bar, hints])
            self.assertLessEqual(logo.region.bottom, version.region.y)
            self.assertLessEqual(version.region.bottom, input_bar.region.y)
            self.assertLessEqual(input_bar.region.bottom, hints.region.y)
            self.assertLessEqual(hints.region.bottom, screen.region.bottom)

            # Ctrl+L brings logo back after a command.
            await self._run_command(pilot, "battery")
            self.assertFalse(screen.has_class("home"))
            await pilot.press("ctrl+l")
            await pilot.pause()
            self.assertTrue(screen.has_class("home"))

    def _rendered_lines(self, screen) -> list[str]:
        strips = screen._compositor.render_strips(screen.size)
        return [strip.text for strip in strips]

    def _assert_logo_centered(self, screen, logo) -> None:
        lines = self._rendered_lines(screen)
        logo_lines = lines[logo.region.y : logo.region.bottom]
        self.assertTrue(logo_lines, "Logo has no rendered lines")
        width = screen.region.width
        for line in logo_lines:
            self.assertEqual(len(line), width)
        left_spaces = min(len(line) - len(line.lstrip()) for line in logo_lines)
        right_spaces = min(len(line) - len(line.rstrip()) for line in logo_lines)
        self.assertLessEqual(
            abs(left_spaces - right_spaces),
            1,
            f"Logo not centred at {width} cols: left={left_spaces}, right={right_spaces}, lines={logo_lines!r}",
        )

    async def test_logo_centered_rendered_56_and_40_cols(self) -> None:
        self.assertEqual(len({len(row) for row in LOGO_ROWS}), 1)
        for cols in (56, 40):
            app = JarvisApp(platform=self.platform)
            async with app.run_test(size=(cols, 20)) as pilot:
                await pilot.pause()
                screen = app.screen
                logo = screen.query_one("#logo")
                self._assert_logo_centered(screen, logo)


if __name__ == "__main__":
    unittest.main()
