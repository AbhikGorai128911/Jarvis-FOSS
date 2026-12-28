"""Regression tests for relative volume envelopes and /help text."""

from __future__ import annotations

import json
import unittest
from unittest.mock import patch

from jarvis_foss.core.router import CommandRouter
from jarvis_foss.platforms.termux import TermuxPlatform
from jarvis_foss.tui.app import JarvisApp
from jarvis_foss.tui.screens import HELP_TEXT
from jarvis_foss.tui.widgets import OutputLog

STREAMS = ("alarm", "music", "notification", "ring", "system", "call")


class _FakeProc:
    def __init__(self, stdout: bytes = b"{}", stderr: bytes = b"", returncode: int = 0) -> None:
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode

    async def communicate(self):
        return self.stdout, self.stderr

    async def wait(self):
        return None

    def kill(self):
        return None


def _volume_stdout(max_volume: int = 30) -> bytes:
    payload = [
        {"stream": stream, "volume": 3, "max_volume": max_volume}
        for stream in STREAMS
    ]
    return json.dumps(payload).encode()


def _real_platform() -> TermuxPlatform:
    platform = TermuxPlatform()
    platform._missing_tools = []
    return platform


def _output_text(output: OutputLog) -> str:
    return "\n".join(line.text for line in output.lines)


class TestRelativeVolumeEnvelope(unittest.IsolatedAsyncioTestCase):
    async def _run_typed(self, raw: str, volume_stdout: bytes):
        platform = _real_platform()
        router = CommandRouter(platform)
        calls: list[list[str]] = []

        def fake_exec(*args, **kwargs):
            argv = [str(arg) for arg in args]
            calls.append(argv)
            if argv == ["termux-volume"]:
                return _FakeProc(volume_stdout)
            return _FakeProc()

        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=fake_exec,
        ):
            response = await router.execute_raw(raw)
        return response, calls, router

    async def test_relative_volume_envelope_holds_level_sent(self) -> None:
        cases = (
            ("set volume to max", 30, 30),
            ("set volume to half", 30, 15),
            ("set volume to 50 percent", 30, 15),
            ("set volume to 25%", 30, 8),
        )
        for phrase, max_volume, expected in cases:
            with self.subTest(phrase=phrase):
                response, calls, router = await self._run_typed(
                    phrase, _volume_stdout(max_volume)
                )
                self.assertTrue(response.ok, response.message)
                self.assertEqual(
                    calls,
                    [
                        ["termux-volume"],
                        ["termux-volume", "music", str(expected)],
                    ],
                )
                self.assertIsNotNone(router.last_request)
                self.assertEqual(
                    router.last_request.args["level"], expected
                )
                self.assertEqual(
                    router.last_request.to_dict()["args"]["level"], expected
                )
                self.assertNotIn(
                    ["termux-volume", "music", "0"], calls
                )

    async def test_unreadable_max_sets_nothing_and_clears_request(self) -> None:
        payloads = (
            b"[]",
            b'[{"stream": "music", "volume": 3, "max_volume": null}]',
            b'[{"stream": "music", "volume": 3}]',
        )
        for payload in payloads:
            with self.subTest(payload=payload):
                response, calls, router = await self._run_typed(
                    "set volume to half", payload
                )
                self.assertFalse(response.ok)
                self.assertIn(
                    "Could not read max volume", response.message
                )
                self.assertEqual(calls, [["termux-volume"]])
                self.assertIsNone(router.last_request)

    async def test_failed_volume_read_sets_nothing_and_clears_request(self) -> None:
        platform = _real_platform()
        router = CommandRouter(platform)
        calls: list[list[str]] = []

        def fake_exec(*args, **kwargs):
            argv = [str(arg) for arg in args]
            calls.append(argv)
            return _FakeProc(stderr=b"volume read failed", returncode=1)

        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=fake_exec,
        ):
            response = await router.execute_raw("set volume to max")
        self.assertFalse(response.ok)
        self.assertEqual(calls, [["termux-volume"]])
        self.assertIsNone(router.last_request)


class TestRelativeVolumeDebugScreen(unittest.IsolatedAsyncioTestCase):
    async def _run_command(self, pilot, app, text: str) -> None:
        input_widget = app.screen.query_one("#command-input")
        input_widget.value = text
        input_widget.focus()
        await pilot.press("enter")
        await pilot.pause()

    async def test_debug_shows_real_level_sent(self) -> None:
        platform = _real_platform()
        app = JarvisApp(platform=platform)
        calls: list[list[str]] = []

        def fake_exec(*args, **kwargs):
            argv = [str(arg) for arg in args]
            calls.append(argv)
            if argv == ["termux-volume"]:
                return _FakeProc(_volume_stdout(30))
            return _FakeProc()

        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=fake_exec,
        ):
            async with app.run_test(size=(40, 20)) as pilot:
                await pilot.pause()
                await self._run_command(pilot, app, "/debug")
                await self._run_command(pilot, app, "set volume to half")
                text = _output_text(app.screen.query_one("#output"))

        start = text.index("{\n")
        end = text.index("\n}\n", start) + 3
        envelope = json.loads(text[start:end])
        self.assertEqual(envelope["intent"], "volume.set")
        self.assertEqual(envelope["args"]["level"], 15)
        self.assertIn("Volume music set to 15.", text)
        self.assertEqual(
            calls,
            [
                ["termux-volume"],
                ["termux-volume", "music", "15"],
            ],
        )

    async def test_debug_shows_no_request_when_max_unreadable(self) -> None:
        platform = _real_platform()
        app = JarvisApp(platform=platform)
        calls: list[list[str]] = []

        def fake_exec(*args, **kwargs):
            argv = [str(arg) for arg in args]
            calls.append(argv)
            if argv == ["termux-volume"]:
                return _FakeProc(b"[]")
            return _FakeProc()

        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=fake_exec,
        ):
            async with app.run_test(size=(40, 20)) as pilot:
                await pilot.pause()
                await self._run_command(pilot, app, "/debug")
                await self._run_command(pilot, app, "set volume to max")
                text = _output_text(app.screen.query_one("#output"))

        self.assertIn("no request", text)
        self.assertNotIn('"intent": "volume.set"', text)
        self.assertNotIn("Volume music set", text)
        self.assertEqual(calls, [["termux-volume"]])


class TestHelpText(unittest.IsolatedAsyncioTestCase):
    def test_help_lines_and_commands(self) -> None:
        self.assertIn("  play <file>", HELP_TEXT)
        self.assertNotIn("media play <file>", HELP_TEXT)
        self.assertIn(
            "  volume <stream> <l>  Set stream volume", HELP_TEXT
        )
        for line in HELP_TEXT.splitlines():
            self.assertLessEqual(len(line), 40)

    async def test_help_stream_line_renders_on_screen(self) -> None:
        platform = _real_platform()
        app = JarvisApp(platform=platform)
        height = len(HELP_TEXT.splitlines()) + 20
        async with app.run_test(size=(40, height)) as pilot:
            await pilot.pause()
            input_widget = app.screen.query_one("#command-input")
            input_widget.value = "/help"
            input_widget.focus()
            await pilot.press("enter")
            await pilot.pause()

            screen = app.screen
            output = screen.query_one("#output")
            self.assertIn(
                "volume <stream> <l>", _output_text(output)
            )
            self.assertIn("play <file>", _output_text(output))

            strips = screen._compositor.render_strips(screen.size)
            rendered = []
            for y, strip in enumerate(strips):
                if output.region.y <= y < output.region.bottom:
                    self.assertLessEqual(len(strip.text), 40)
                    rendered.append(strip.text)
            rendered_text = "\n".join(rendered)
            self.assertIn("volume <stream> <l>", rendered_text)
            self.assertIn("<stream>", rendered_text)
            self.assertIn("<l>", rendered_text)
            self.assertIn("play <file>", rendered_text)


if __name__ == "__main__":
    unittest.main()
