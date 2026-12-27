"""Pipeline tests for the extended smart parser.

Every phrase is parsed by the real parser and dispatched through the real
CommandRouter and TermuxPlatform. Only ``asyncio.create_subprocess_exec`` and
temporary media paths/file checks are mocked.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jarvis_foss.core.parser import ParseError, parse_command
from jarvis_foss.core.router import CommandRouter
from jarvis_foss.platforms.termux import TermuxPlatform

DATA_DIR = Path(__file__).parent / "data"
NEW_INTENTS = (
    "wifi.get",
    "location.get",
    "photo.take",
    "record.start",
    "record.stop",
    "media.pause",
    "media.resume",
    "media.stop",
    "speech.listen",
)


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


def _real_platform() -> TermuxPlatform:
    platform = TermuxPlatform()
    platform._missing_tools = []
    return platform


def _phrases() -> list[dict]:
    return json.loads((DATA_DIR / "phrases.json").read_text())


def _must_not() -> list[dict]:
    return json.loads((DATA_DIR / "must_not.json").read_text())


class TestSmartNewPipeline(unittest.IsolatedAsyncioTestCase):
    async def run_phrase(self, phrase: str):
        platform = _real_platform()
        router = CommandRouter(platform)
        calls: list[list[str]] = []

        def fake_exec(*args, **kwargs):
            argv = [str(arg) for arg in args]
            calls.append(argv)
            if argv and argv[0] == "termux-camera-photo":
                with open(argv[-1], "wb") as fh:
                    fh.write(b"fake-jpeg")
                return _FakeProc(b"")
            if argv == ["termux-wifi-connectioninfo"]:
                return _FakeProc(
                    b'{"ssid": "TestNet", "rssi": -50, '
                    b'"frequency_mhz": 2412}'
                )
            if argv and argv[0] == "termux-location":
                return _FakeProc(b"{}")
            if argv and argv[0] == "termux-media-player":
                return _FakeProc(b"Playback updated\n")
            if argv and argv[0] == "termux-speech-to-text":
                return _FakeProc(b"hello\n")
            if argv and argv[0] == "termux-microphone-record":
                if "-i" in argv:
                    return _FakeProc(b'{"isRecording": false}')
                return _FakeProc(b"")
            return _FakeProc()

        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        media_root = os.path.join(tmp, "media")
        with patch(
            "jarvis_foss.platforms.termux._MEDIA_ROOT", media_root
        ), patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=fake_exec,
        ):
            response = await router.execute_raw(phrase)
        return response, calls, media_root

    async def test_phrases_have_at_least_ten_per_new_intent(self) -> None:
        counts: dict[str, int] = {}
        for entry in _phrases():
            counts[entry["intent"]] = counts.get(entry["intent"], 0) + 1
        for intent in NEW_INTENTS:
            self.assertGreaterEqual(counts.get(intent, 0), 10, intent)

    async def test_new_phrases_parse_as_smart(self) -> None:
        for entry in _phrases():
            if entry["intent"] not in NEW_INTENTS:
                continue
            with self.subTest(text=entry["text"]):
                request = parse_command(entry["text"])
                self.assertEqual(request.intent, entry["intent"])
                self.assertEqual(request.source["match"], "smart")

    async def test_wifi_phrases_pipeline(self) -> None:
        entries = [e for e in _phrases() if e["intent"] == "wifi.get"]
        for entry in entries:
            with self.subTest(text=entry["text"]):
                response, calls, _ = await self.run_phrase(entry["text"])
                self.assertTrue(response.ok, response.message)
                self.assertEqual(response.intent, "wifi.get")
                self.assertEqual(calls, [["termux-wifi-connectioninfo"]])

    async def test_location_phrases_pipeline(self) -> None:
        entries = [e for e in _phrases() if e["intent"] == "location.get"]
        for entry in entries:
            with self.subTest(text=entry["text"]):
                response, calls, _ = await self.run_phrase(entry["text"])
                self.assertTrue(response.ok, response.message)
                self.assertEqual(response.intent, "location.get")
                self.assertEqual(
                    calls, [["termux-location", "-p", "gps", "-r", "once"]]
                )

    async def test_photo_phrases_pipeline(self) -> None:
        entries = [e for e in _phrases() if e["intent"] == "photo.take"]
        for entry in entries:
            with self.subTest(text=entry["text"]):
                request = parse_command(entry["text"])
                camera_id = "1" if request.args["camera"] == "front" else "0"
                response, calls, media_root = await self.run_phrase(
                    entry["text"]
                )
                self.assertTrue(response.ok, response.message)
                self.assertEqual(response.intent, "photo.take")
                self.assertEqual(len(calls), 1)
                argv = calls[0]
                self.assertEqual(
                    argv[:3], ["termux-camera-photo", "-c", camera_id]
                )
                self.assertRegex(
                    argv[3],
                    re.escape(media_root) + r"/photo_\d{8}-\d{6}\.jpg$",
                )
                self.assertTrue(os.path.isfile(argv[3]))
                self.assertGreater(os.path.getsize(argv[3]), 0)

    async def test_record_start_phrases_pipeline(self) -> None:
        entries = [e for e in _phrases() if e["intent"] == "record.start"]
        for entry in entries:
            with self.subTest(text=entry["text"]):
                response, calls, media_root = await self.run_phrase(
                    entry["text"]
                )
                self.assertTrue(response.ok, response.message)
                self.assertEqual(response.intent, "record.start")
                self.assertEqual(len(calls), 1)
                argv = calls[0]
                self.assertEqual(argv[:2], ["termux-microphone-record", "-f"])
                self.assertRegex(
                    argv[2],
                    re.escape(media_root)
                    + r"/recording_\d{8}-\d{6}\.amr$",
                )
                self.assertEqual(
                    argv[3:],
                    [
                        "-l", "300",
                        "-e", "amr_nb",
                        "-b", "12.2",
                        "-r", "8000",
                        "-c", "1",
                    ],
                )

    async def test_record_stop_phrases_pipeline(self) -> None:
        entries = [e for e in _phrases() if e["intent"] == "record.stop"]
        for entry in entries:
            with self.subTest(text=entry["text"]):
                response, calls, _ = await self.run_phrase(entry["text"])
                self.assertTrue(response.ok, response.message)
                self.assertEqual(response.intent, "record.stop")
                self.assertEqual(
                    calls,
                    [
                        ["termux-microphone-record", "-q"],
                        ["termux-microphone-record", "-i"],
                    ],
                )

    async def test_record_start_then_stop_shares_path(self) -> None:
        platform = _real_platform()
        router = CommandRouter(platform)
        calls: list[list[str]] = []

        def fake_exec(*args, **kwargs):
            argv = [str(arg) for arg in args]
            calls.append(argv)
            if "-i" in argv:
                return _FakeProc(b'{"isRecording": false}')
            return _FakeProc(b"")

        with tempfile.TemporaryDirectory() as tmp, patch(
            "jarvis_foss.platforms.termux._MEDIA_ROOT",
            os.path.join(tmp, "media"),
        ), patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=fake_exec,
        ):
            start = await router.execute_raw("start recording")
            stop = await router.execute_raw("stop the recording")

        self.assertTrue(start.ok, start.message)
        self.assertTrue(stop.ok, stop.message)
        path = start.data["path"]
        self.assertEqual(stop.data["path"], path)
        self.assertEqual(calls[0][:2], ["termux-microphone-record", "-f"])
        self.assertEqual(calls[0][2], path)
        self.assertEqual(calls[1], ["termux-microphone-record", "-q"])
        self.assertEqual(calls[2], ["termux-microphone-record", "-i"])

    async def test_media_phrases_pipeline(self) -> None:
        expected = {
            "media.pause": [["termux-media-player", "pause"]],
            "media.resume": [["termux-media-player", "play"]],
            "media.stop": [["termux-media-player", "stop"]],
        }
        for intent, expected_calls in expected.items():
            entries = [e for e in _phrases() if e["intent"] == intent]
            for entry in entries:
                with self.subTest(text=entry["text"]):
                    response, calls, _ = await self.run_phrase(entry["text"])
                    self.assertTrue(response.ok, response.message)
                    self.assertEqual(response.intent, intent)
                    self.assertEqual(calls, expected_calls)

    async def test_speech_listen_phrases_pipeline(self) -> None:
        entries = [e for e in _phrases() if e["intent"] == "speech.listen"]
        for entry in entries:
            with self.subTest(text=entry["text"]):
                response, calls, _ = await self.run_phrase(entry["text"])
                self.assertTrue(response.ok, response.message)
                self.assertEqual(response.intent, "speech.listen")
                self.assertEqual(calls, [["termux-speech-to-text"]])

    async def test_must_not_run_pipeline(self) -> None:
        entries = _must_not()
        self.assertTrue(entries)
        for entry in entries:
            with self.subTest(text=entry["text"]):
                with self.assertRaises(ParseError):
                    parse_command(entry["text"])
                response, calls, _ = await self.run_phrase(entry["text"])
                self.assertFalse(response.ok)
                self.assertEqual(calls, [])
                if entry["reason"] == "negation":
                    self.assertEqual(response.message, "Okay, doing nothing.")

    async def test_share_location_never_reads_location(self) -> None:
        for phrase in ("share my location", "send my location"):
            with self.subTest(text=phrase):
                response, calls, _ = await self.run_phrase(phrase)
                self.assertFalse(response.ok)
                self.assertEqual(calls, [])
                self.assertFalse(
                    any(
                        call and call[0] == "termux-location"
                        for call in calls
                    )
                )


if __name__ == "__main__":
    unittest.main()
