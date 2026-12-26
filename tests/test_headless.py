"""Headless tests for Jarvis-FOSS TUI using App.run_test at 40x20.

These tests exercise the full Textual app without real hardware, using a
FakePlatform. They must pass before v0.1 is considered done.
"""

import unittest

from jarvis_foss.tui.app import JarvisApp
from jarvis_foss.tui.screens import MainScreen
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


if __name__ == "__main__":
    unittest.main()
