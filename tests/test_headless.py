"""Headless tests for Jarvis-FOSS TUI using App.run_test at 40x20.

These tests exercise the full Textual app without real hardware, using a
FakePlatform. They must pass before v0.1 is considered done.
"""

import unittest
from unittest.mock import MagicMock, patch

from jarvis_foss.tui.app import JarvisApp
from jarvis_foss.tui.screens import MainScreen
from jarvis_foss.tui.theme import LOGO_ROWS
from jarvis_foss.tui.widgets import KeyHints, OutputLog
from tests.fake_platform import FakePlatform
from jarvis_foss.core.models import BatteryInfo
from jarvis_foss.platforms.base import PlatformError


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

    async def _run_command(self, pilot, text: str, app=None) -> None:
        """Type a command into the focused input and press Enter."""
        target_app = app or self.app
        screen = target_app.screen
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
            # Placeholder mentions /help
            self.assertEqual(input_widget.placeholder, "Type a command... (/help)")

    async def test_slash_help(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await self._run_command(pilot, "/help")
            screen = self.app.screen
            output = screen.query_one("#output")
            text = output_text(output)
            self.assertIn("/help", text)
            self.assertIn("/clear", text)
            self.assertIn("/exit", text)
            self.assertIn("battery", text)
            self.assertIn("torch", text)

    async def test_slash_clear(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await self._run_command(pilot, "/help")
            output = self.app.screen.query_one("#output")
            self.assertIn("/help", output_text(output))

            await self._run_command(pilot, "/clear")
            output = self.app.screen.query_one("#output")
            self.assertNotIn("/help", output_text(output))
            self.assertTrue(self.app.screen.has_class("home"))

    async def test_slash_case_and_spaces(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await self._run_command(pilot, "/HELP")
            output = self.app.screen.query_one("#output")
            self.assertIn("/help", output_text(output))

            await self._run_command(pilot, "   /exit   ")
            self.assertFalse(self.app.is_running)

    async def test_unknown_slash_command(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await self._run_command(pilot, "/abc")
            screen = self.app.screen
            output = screen.query_one("#output")
            text = output_text(output)
            self.assertIn("Unknown slash command", text)
            self.assertIn("/help", text)

    async def test_slash_input_never_reaches_router(self) -> None:
        """Slash commands must not call the parser or router."""
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            router = self.app.screen._router
            with patch.object(router, "execute", side_effect=AssertionError("router must not be called for slash input")):
                await self._run_command(pilot, "/help")
                await self._run_command(pilot, "/clear")

    async def test_slash_input_never_reaches_parser(self) -> None:
        """Slash commands must not call the parser."""
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            with patch(
                "jarvis_foss.core.parser.parse_command",
                side_effect=AssertionError("parser must not be called for slash input"),
            ):
                await self._run_command(pilot, "/abc")

    async def test_plain_exit_does_not_quit(self) -> None:
        """Plain 'exit' without '/' is an unknown backend command, not a quit."""
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await self._run_command(pilot, "exit")
            screen = self.app.screen
            output = screen.query_one("#output")
            text = output_text(output)
            self.assertTrue(self.app.is_running)
            self.assertIn("Unknown command", text)
            self.assertIn("/help", text)

    async def test_help_command_without_slash_is_unknown(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await self._run_command(pilot, "help")
            output = self.app.screen.query_one("#output")
            text = output_text(output)
            self.assertIn("Unknown command", text)
            self.assertIn("/help", text)

    async def test_clear_command_without_slash_is_unknown(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await self._run_command(pilot, "clear")
            output = self.app.screen.query_one("#output")
            text = output_text(output)
            self.assertIn("Unknown command", text)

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
            await self._run_command(pilot, "/help")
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

            # First command hides logo and shows output; /clear brings logo back.
            await self._run_command(pilot, "/help")
            self.assertFalse(screen.has_class("home"))
            self.assertTrue(output.display)
            self._assert_no_vertical_overlap([output, input_bar, hints])

            await self._run_command(pilot, "/clear")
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

    # --- New backend command tests at 40 columns ---

    async def test_clip_commands_40_cols(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await self._run_command(pilot, "clip set Hello World")
            output = self.app.screen.query_one("#output")
            self.assertIn("Clipboard set.", output_text(output))
            self.assertEqual(self.platform.clipboard_text, "Hello World")

            await self._run_command(pilot, "clip get")
            output = self.app.screen.query_one("#output")
            self.assertIn("Clipboard: Hello World", output_text(output))

    async def test_clip_set_preserves_case_40_cols(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await self._run_command(pilot, "clip set HeLLo WoRLD")
            self.assertEqual(self.platform.clipboard_text, "HeLLo WoRLD")

    async def test_volume_commands_40_cols(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await self._run_command(pilot, "volume")
            output = self.app.screen.query_one("#output")
            self.assertIn("Music: 7/15", output_text(output))

            await self._run_command(pilot, "volume music 7")
            output = self.app.screen.query_one("#output")
            self.assertIn("Volume music set to 7.", output_text(output))
            self.assertEqual(self.platform.volume_set_calls, [("music", 7)])

    async def test_brightness_command_40_cols(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await self._run_command(pilot, "brightness 128")
            output = self.app.screen.query_one("#output")
            self.assertIn("Brightness set to 128.", output_text(output))
            self.assertEqual(self.platform.brightness_set_calls, [128])

    async def test_vibrate_command_40_cols(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await self._run_command(pilot, "vibrate")
            output = self.app.screen.query_one("#output")
            self.assertIn("Device vibrated for 1s.", output_text(output))
            self.assertEqual(self.platform.vibrate_calls, 1)

    async def test_toast_notify_say_preserve_case_40_cols(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await self._run_command(pilot, "toast HeLLo WoRLD")
            output = self.app.screen.query_one("#output")
            self.assertIn("Toast shown.", output_text(output))
            self.assertEqual(self.platform.toast_texts, ["HeLLo WoRLD"])

            await self._run_command(pilot, "notify My Title")
            output = self.app.screen.query_one("#output")
            self.assertIn("Notification shown.", output_text(output))
            self.assertEqual(self.platform.notify_texts, ["My Title"])

            await self._run_command(pilot, "say SpOkEn TeXt")
            output = self.app.screen.query_one("#output")
            self.assertIn("Spoken.", output_text(output))
            self.assertEqual(self.platform.speak_texts, ["SpOkEn TeXt"])

    async def test_wifi_command_40_cols(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await self._run_command(pilot, "wifi")
            output = self.app.screen.query_one("#output")
            self.assertIn("SSID: MyNetwork", output_text(output))

    async def test_location_command_40_cols(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await self._run_command(pilot, "location")
            output = self.app.screen.query_one("#output")
            self.assertIn("Latitude: -26.2041", output_text(output))

    async def test_output_wrapping_40_and_56_cols(self) -> None:
        for cols in (40, 56):
            app = JarvisApp(platform=self.platform)
            async with app.run_test(size=(cols, 20)) as pilot:
                await pilot.pause()
                # Patch get_wifi to return a long line with spaces
                async def long_wifi():
                    return ("SSID: MyVeryLongNetworkNameThatExceedsFortyColumns "
                            "Signal: -65 dBm Frequency: 2412 MHz")
                app._platform.get_wifi = long_wifi

                await self._run_command(pilot, "wifi", app=app)
                output = app.screen.query_one("#output")
                text = output_text(output)
                # Content must still be present, just wrapped
                self.assertIn("Signal: -65 dBm", text)
                self.assertIn("Frequency: 2412", text)
                self.assertIn("MHz", text)

                # Rendered strips must all fit within the column width
                # (wrapping, not truncation).
                screen = app.screen
                strips = screen._compositor.render_strips(screen.size)
                output_top = output.region.y
                output_bottom = output.region.bottom
                for y, strip in enumerate(strips):
                    if output_top <= y < output_bottom:
                        self.assertLessEqual(
                            len(strip.text), cols,
                            f"Rendered line too long at {cols} cols (not wrapped): {strip.text!r}",
                        )

    async def test_long_line_last_word_visible_40_and_56_cols(self) -> None:
        """The LAST word of a long line must be visible on screen
        (not clipped by RichLog's default min_width=78)."""
        for cols in (40, 56):
            app = JarvisApp(platform=self.platform)
            async with app.run_test(size=(cols, 20)) as pilot:
                await pilot.pause()
                # Patch get_wifi to return a long line ending with ENDWORD
                async def long_wifi():
                    return ("SSID: MyVeryLongNetworkName ENDWORD")
                app._platform.get_wifi = long_wifi

                await self._run_command(pilot, "wifi", app=app)
                import asyncio

                orb = app.screen.query_one("#orb")
                loop = asyncio.get_running_loop()
                deadline = loop.time() + 5.0
                while orb.display:
                    if loop.time() >= deadline:
                        self.fail(
                            f"Orb did not disappear within timeout at {cols} cols"
                        )
                    await asyncio.sleep(0.01)
                output = app.screen.query_one("#output")
                text = output_text(output)
                self.assertIn("ENDWORD", text,
                              f"Last word not in output text at {cols} cols")

                # Rendered strips must contain the last word within the
                # output region (not just the raw text buffer).
                screen = app.screen
                strips = screen._compositor.render_strips(screen.size)
                output_top = output.region.y
                output_bottom = output.region.bottom
                rendered_output = " ".join(
                    strip.text for y, strip in enumerate(strips)
                    if output_top <= y < output_bottom
                )
                self.assertIn("ENDWORD", rendered_output,
                              f"Last word not visible on screen at {cols} cols")

    async def test_location_one_item_per_line(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await self._run_command(pilot, "location")
            output = self.app.screen.query_one("#output")
            text = output_text(output)
            self.assertIn("Latitude: -26.2041", text)
            self.assertIn("Longitude: 28.0473", text)
            self.assertIn("Altitude: -500.0 m", text)
            self.assertIn("Accuracy: ±10 m", text)

            # Each item should be on its own line.
            lines = text.splitlines()
            lat_lines = [l for l in lines if l.startswith("Latitude:")]
            lon_lines = [l for l in lines if l.startswith("Longitude:")]
            alt_lines = [l for l in lines if l.startswith("Altitude:")]
            acc_lines = [l for l in lines if l.startswith("Accuracy:")]
            self.assertEqual(len(lat_lines), 1)
            self.assertEqual(len(lon_lines), 1)
            self.assertEqual(len(alt_lines), 1)
            self.assertEqual(len(acc_lines), 1)

    async def test_volume_level_defaults_to_music_40_cols(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await self._run_command(pilot, "volume 7")
            output = self.app.screen.query_one("#output")
            self.assertIn("Volume music set to 7.", output_text(output))
            self.assertEqual(self.platform.volume_set_calls, [("music", 7)])

    async def test_volume_media_alias_40_cols(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await self._run_command(pilot, "volume media 5")
            output = self.app.screen.query_one("#output")
            self.assertIn("Volume music set to 5.", output_text(output))
            self.assertEqual(self.platform.volume_set_calls, [("music", 5)])

    async def test_vibrate_with_seconds_40_cols(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await self._run_command(pilot, "vibrate 3")
            output = self.app.screen.query_one("#output")
            self.assertIn("Device vibrated for 3s.", output_text(output))

    async def test_error_json_from_termux_never_shows_success(self) -> None:
        """A termux command returning {"error": ...} must show a plain error,
        never a success message."""
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()

            # Simulate termux-brightness returning {"error": ...} with exit 0
            self.platform._raise_on_brightness = PlatformError(
                "Termux:API error from termux-brightness: Need WRITE_SETTINGS permission"
            )

            await self._run_command(pilot, "brightness 128")
            output = self.app.screen.query_one("#output")
            text = output_text(output)
            # Error message may wrap across lines; check key parts are present
            self.assertIn("Termux:API error from", text)
            self.assertIn("termux-brightness", text)
            self.assertIn("WRITE_SETTINGS", text)
            self.assertIn("permission", text)
            self.assertNotIn("Brightness set", text)


if __name__ == "__main__":
    unittest.main()

