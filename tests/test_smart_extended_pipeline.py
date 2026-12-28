"""Extended smart parser tests from typed text through real TermuxPlatform.

Only ``asyncio.create_subprocess_exec`` is mocked. Every JSON phrase is run
through the real parser, router and TermuxPlatform, asserting exact argv.
"""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jarvis_foss.core.parser import ParseError, parse_command
from jarvis_foss.core.router import CommandRouter
from jarvis_foss.platforms.termux import TermuxPlatform

DATA_DIR = Path(__file__).parent / "data"
STREAMS = ("alarm", "music", "notification", "ring", "system", "call")


class _FakeProc:
    def __init__(self, stdout: bytes = b"{}") -> None:
        self.stdout = stdout
        self.stderr = b""
        self.returncode = 0

    async def communicate(self):
        return self.stdout, self.stderr

    async def wait(self):
        return None

    def kill(self):
        return None


def _streams_json(max_volume: int) -> bytes:
    payload = [
        {"stream": stream, "volume": 3, "max_volume": max_volume}
        for stream in STREAMS
    ]
    return json.dumps(payload).encode()


def _real_platform() -> TermuxPlatform:
    platform = TermuxPlatform()
    platform._missing_tools = []
    return platform


def _normalize_argv(argv: list[str]) -> list[str]:
    if argv and argv[0] == "termux-camera-photo":
        return argv[:3] + ["<photo>"]
    if argv and argv[0] == "termux-microphone-record" and "-f" in argv:
        index = argv.index("-f")
        return argv[: index + 1] + ["<recording>"] + argv[index + 2 :]
    if argv and argv[0] == "termux-storage-get":
        return [argv[0], "<PICK_PATH>"]
    return argv


async def _instant_sleep(*_args, **_kwargs) -> None:
    return None


class TestSmartExtendedPipeline(unittest.IsolatedAsyncioTestCase):
    async def run_phrase(self, phrase: str, max_volume: int = 15):
        platform = _real_platform()
        router = CommandRouter(platform)
        argv_calls: list[list[str]] = []

        def fake_exec(*args, **kwargs):
            argv = [str(arg) for arg in args]
            argv_calls.append(argv)
            if argv and argv[0] == "termux-camera-photo":
                with open(argv[-1], "wb") as fh:
                    fh.write(b"fake-jpeg")
            if argv and argv[0] == "termux-storage-get":
                os.makedirs(os.path.dirname(argv[1]), exist_ok=True)
                with open(argv[1], "wb") as fh:
                    fh.write(b"picked")
                return _FakeProc(b"")
            if argv and argv[0] == "termux-fingerprint":
                return _FakeProc(
                    b'{"errors": [], "failed_attempts": 0, '
                    b'"auth_result": "AUTH_RESULT_SUCCESS"}'
                )
            if argv and argv[0] == "termux-media-scan":
                return _FakeProc(b"Finished scanning 1 file(s)\n")
            if argv == ["termux-sensor", "-l"]:
                return _FakeProc(
                    json.dumps(
                        {
                            "sensors": [
                                "uncali_acc",
                                "linear_acc",
                                "bma5xy_acc",
                                "uncali_mag",
                                "qmc6308",
                                "stk3a8x_als",
                                "orientation",
                            ]
                        }
                    ).encode()
                )
            if argv and argv[0] == "termux-sensor" and "-s" in argv:
                name = argv[argv.index("-s") + 1]
                values = {
                    "stk3a8x_als": [2],
                    "orientation": [152, 0, 0],
                    "bma5xy_acc": [0.1, 9.8, 0.2],
                    "qmc6308": [10.0, 20.0, 30.0],
                }.get(name, [1])
                return _FakeProc(
                    json.dumps({name: {"values": values}}).encode()
                )
            if argv == ["termux-volume"]:
                return _FakeProc(_streams_json(max_volume))
            if argv == ["termux-battery-status"]:
                return _FakeProc(
                    b'{"percentage": 85, "status": "CHARGING", '
                    b'"temperature": 30, "health": "GOOD"}'
                )
            return _FakeProc()

        with tempfile.TemporaryDirectory() as tmp, patch(
            "jarvis_foss.platforms.termux._MEDIA_ROOT",
            os.path.join(tmp, "media"),
        ), patch(
            "jarvis_foss.platforms.termux.asyncio.sleep",
            new=_instant_sleep,
        ), patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=fake_exec,
        ):
            response = await router.execute_raw(phrase)
        return response, [_normalize_argv(argv) for argv in argv_calls]

    async def test_json_phrases(self) -> None:
        phrases = json.loads((DATA_DIR / "phrases.json").read_text())
        counts: dict[str, int] = {}
        for entry in phrases:
            text = entry["text"]
            intent = entry["intent"]
            counts[intent] = counts.get(intent, 0) + 1
            with self.subTest(text=text):
                req = parse_command(text)
                self.assertEqual(req.intent, intent)

                response, argv_calls = await self.run_phrase(text)
                self.assertTrue(response.ok, response.message)
                self.assertEqual(response.intent, intent)
                self.assertEqual(argv_calls, entry["argv"])

        for intent in (
            "battery.get",
            "volume.get",
            "volume.set",
            "brightness.set",
            "vibrate",
            "camera.info",
            "audio.info",
            "wifi.scan",
            "sensor.list",
            "network.status",
            "wake.set",
            "wifi.set",
            "fingerprint.auth",
            "file.scan",
            "file.pick",
        ):
            self.assertGreaterEqual(counts.get(intent, 0), 10, intent)

    async def test_relative_volume_uses_volume_set_message(self) -> None:
        for phrase in (
            "set volume to half",
            "set volume to max",
            "set volume to 50 percent",
        ):
            with self.subTest(phrase=phrase):
                response, argv_calls = await self.run_phrase(phrase)
                self.assertTrue(response.ok, response.message)
                self.assertEqual(response.intent, "volume.set")
                self.assertTrue(response.message.startswith("Volume "))
                self.assertIn("set to", response.message)
                self.assertEqual(argv_calls[0], ["termux-volume"])
                self.assertEqual(argv_calls[1][0], "termux-volume")

    async def test_relative_volume_reads_platform_max(self) -> None:
        cases = (
            ("set volume to max", "30"),
            ("set volume to half", "15"),
            ("set volume to 50 percent", "15"),
            ("set volume to 25%", "8"),
        )
        for phrase, expected in cases:
            with self.subTest(phrase=phrase):
                response, argv_calls = await self.run_phrase(
                    phrase, max_volume=30
                )
                self.assertTrue(response.ok, response.message)
                self.assertEqual(
                    argv_calls,
                    [["termux-volume"], ["termux-volume", "music", expected]],
                )

    async def test_must_not_json(self) -> None:
        entries = json.loads((DATA_DIR / "must_not.json").read_text())
        self.assertTrue(entries)
        for entry in entries:
            text = entry["text"]
            with self.subTest(text=text):
                with self.assertRaises(ParseError):
                    parse_command(text)
                response, argv_calls = await self.run_phrase(text)
                self.assertFalse(response.ok)
                self.assertEqual(argv_calls, [])
                if entry["reason"] == "negation":
                    self.assertEqual(response.message, "Okay, doing nothing.")

    async def test_out_of_range_values_run_nothing(self) -> None:
        cases = (
            ("set volume to 150 percent", "Percentage 150 must be between 0 and 100."),
            ("set volume to -1", "Volume level -1 must be >= 0."),
            ("set brightness to 300", "Brightness 300 must be between 0 and 255."),
            ("set brightness to 150 percent", "Percentage 150 must be between 0 and 100."),
            ("brightness -1", "Brightness -1 must be between 0 and 255."),
            ("vibrate for 0 seconds", "Vibrate duration 0 must be between 1 and 10 seconds."),
            ("vibrate for 11 seconds", "Vibrate duration 11 must be between 1 and 10 seconds."),
        )
        for phrase, message in cases:
            with self.subTest(phrase=phrase):
                response, argv_calls = await self.run_phrase(phrase)
                self.assertFalse(response.ok)
                self.assertEqual(response.message, message)
                self.assertEqual(argv_calls, [])


if __name__ == "__main__":
    unittest.main()
