"""Headless tests for the /debug app command."""

import json
import unittest
from unittest.mock import patch

from jarvis_foss.core.models import BatteryInfo
from jarvis_foss.tui.app import JarvisApp
from jarvis_foss.tui.screens import HELP_TEXT
from jarvis_foss.tui.widgets import OutputLog
from tests.fake_platform import FakePlatform


def output_text(output: OutputLog) -> str:
    return "\n".join(line.text for line in output.lines)


class TestDebugCommand(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.platform = FakePlatform(
            battery=BatteryInfo(
                percentage=85, status="CHARGING", temperature=32.5
            )
        )
        self.app = JarvisApp(platform=self.platform)

    async def _run_command(self, pilot, text: str) -> None:
        screen = self.app.screen
        input_widget = screen.query_one("#command-input")
        input_widget.value = text
        input_widget.focus()
        await pilot.press("enter")
        await pilot.pause()

    async def test_debug_toggles_on_and_off(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await self._run_command(pilot, "/debug")
            text = output_text(self.app.screen.query_one("#output"))
            self.assertIn("Debug mode ON", text)

            await self._run_command(pilot, "/debug")
            text = output_text(self.app.screen.query_one("#output"))
            self.assertIn("Debug mode OFF", text)

    async def test_debug_never_reaches_parser_or_router(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            router = self.app.screen._router
            with patch.object(
                router,
                "execute_raw",
                side_effect=AssertionError("router must not be called"),
            ), patch(
                "jarvis_foss.core.router.parse_command",
                side_effect=AssertionError("parser must not be called"),
            ), patch(
                "jarvis_foss.core.parser.parse_command",
                side_effect=AssertionError("parser must not be called"),
            ):
                await self._run_command(pilot, "/debug")
                await self._run_command(pilot, "/debug")

    async def test_debug_on_shows_request_envelope_then_reply(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await self._run_command(pilot, "/debug")
            await self._run_command(pilot, "battery")
            text = output_text(self.app.screen.query_one("#output"))

            start = text.index("{\n")
            end = text.index("\n}\n", start) + 3
            envelope = json.loads(text[start:end])
            self.assertEqual(envelope["intent"], "battery.get")
            self.assertEqual(envelope["source"]["rule"], "battery.get")
            self.assertEqual(envelope["source"]["match"], "exact")
            self.assertIn("\n  \"v\": 1,", text)
            self.assertIn("Battery: 85%", text)
            self.assertLess(text.index('"intent": "battery.get"'),
                            text.index("Battery: 85%"))

    async def test_debug_off_shows_no_envelope(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await self._run_command(pilot, "/debug")
            await self._run_command(pilot, "/debug")
            await self._run_command(pilot, "battery")
            text = output_text(self.app.screen.query_one("#output"))
            self.assertNotIn('"intent"', text)
            self.assertNotIn("no request", text)
            self.assertIn("Battery: 85%", text)

    async def test_debug_followup_no_request_then_envelope_when_run(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await self._run_command(pilot, "/debug")
            await pilot.pause()
            await self._run_command(pilot, "set the volume")
            text = output_text(self.app.screen.query_one("#output"))
            self.assertIn("no request", text)
            self.assertIn("What volume level?", text)
            self.assertNotIn('"intent"', text)

            await self._run_command(pilot, "8")
            text = output_text(self.app.screen.query_one("#output"))
            start = text.index("{\n")
            end = text.index("\n}\n", start) + 3
            envelope = json.loads(text[start:end])
            self.assertEqual(envelope["intent"], "volume.set")
            self.assertIn("rule", envelope["source"])
            self.assertIn("match", envelope["source"])
            self.assertIn("Volume music set to 8.", text)

    async def test_debug_did_you_mean_no_request_then_envelope_on_yes(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await self._run_command(pilot, "/debug")
            await self._run_command(pilot, "what is in my clipbaord")
            text = output_text(self.app.screen.query_one("#output"))
            self.assertIn("no request", text)
            self.assertIn("Did you mean:", text)
            self.assertNotIn('"intent"', text)

            await self._run_command(pilot, "yes")
            text = output_text(self.app.screen.query_one("#output"))
            start = text.index("{\n")
            end = text.index("\n}\n", start) + 3
            envelope = json.loads(text[start:end])
            self.assertEqual(envelope["intent"], "clipboard.get")
            self.assertEqual(envelope["source"]["match"], "fuzzy")
            self.assertIn("Clipboard:", text)

    async def test_debug_parse_error_shows_no_request(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await self._run_command(pilot, "/debug")
            await self._run_command(pilot, "bogus")
            text = output_text(self.app.screen.query_one("#output"))
            self.assertIn("no request", text)
            self.assertIn("Unknown command", text)
            self.assertNotIn('"intent"', text)

    async def test_debug_envelope_wraps_cleanly_at_40_columns(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await self._run_command(pilot, "/debug")
            await self._run_command(
                pilot, "clip set " + "A" * 80 + " ENDWORD"
            )
            screen = self.app.screen
            output = screen.query_one("#output")
            strips = screen._compositor.render_strips(screen.size)
            rendered = []
            for y, strip in enumerate(strips):
                if output.region.y <= y < output.region.bottom:
                    self.assertLessEqual(len(strip.text), 40)
                    rendered.append(strip.text)
            self.assertIn("ENDWORD", " ".join(rendered))
            self.assertIn('"match"', output_text(output))

    async def test_help_lists_debug_and_three_natural_examples(self) -> None:
        self.assertIn("/debug", HELP_TEXT)
        self.assertIn("Examples of natural phrases:", HELP_TEXT)
        for line in HELP_TEXT.splitlines():
            self.assertLessEqual(len(line), 40)
        examples = [
            line.strip()
            for line in HELP_TEXT.splitlines()
            if line.startswith("  ") and not line.strip().startswith("/")
        ]
        # Three examples are the final three help lines.
        self.assertEqual(
            examples[-3:],
            ["what's my battery", "turn on the torch", "set volume to 8"],
        )


if __name__ == "__main__":
    unittest.main()
