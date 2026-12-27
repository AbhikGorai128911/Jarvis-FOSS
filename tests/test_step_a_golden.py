"""STEP A golden tests: exact current user-visible behavior.

Every command is exercised from typed text through parser, router and the REAL
TermuxPlatform. Only ``asyncio.create_subprocess_exec`` is mocked (plus
temporary paths / file checks for photo, recording and media files).
The exact ``ok`` value, message and argv calls are recorded here and must not
change during the envelope refactor.
"""

from __future__ import annotations

import asyncio
import os
import re
import tempfile
import unittest
from unittest.mock import patch

from jarvis_foss.core.router import CommandRouter
from jarvis_foss.platforms.termux import TermuxPlatform


class _FakeProc:
    def __init__(
        self,
        stdout: bytes = b"",
        stderr: bytes = b"",
        returncode: int = 0,
        timeout: bool = False,
    ):
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode
        self._timeout = timeout
        self.killed = False
        self.waited = False

    async def communicate(self):
        if self._timeout:
            raise asyncio.TimeoutError()
        return self.stdout, self.stderr

    async def wait(self):
        self.waited = True

    def kill(self):
        self.killed = True


class _ExecMock:
    """Records every argv and yields canned process objects."""

    def __init__(self, procs, on_call=None):
        self.procs = list(procs)
        self.calls: list[list[str]] = []
        self.kwargs: list[dict] = []
        self.on_call = on_call

    def __call__(self, *args, **kwargs):
        self.calls.append(list(args))
        self.kwargs.append(kwargs)
        if self.on_call is not None:
            self.on_call(args)
        if len(self.procs) > 1:
            return self.procs.pop(0)
        return self.procs[0]


def _message(result) -> str:
    # Old router returns CommandResult(.message); refactored router returns a
    # Response whose .message property delegates to core/responder.py.
    if hasattr(result, "message"):
        return result.message
    from jarvis_foss.core.responder import render_response

    return render_response(result)


class GoldenBase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = self._tmp.name
        self.media_root = os.path.join(self.tmp, "media")
        self._media_patch = patch(
            "jarvis_foss.platforms.termux._MEDIA_ROOT", self.media_root
        )
        self._media_patch.start()
        self.addCleanup(self._media_patch.stop)

    def make_platform(self) -> TermuxPlatform:
        platform = TermuxPlatform()
        platform._missing_tools = []
        return platform

    def run_raw(self, router: CommandRouter, raw: str):
        runner = getattr(router, "execute_raw", router.execute)
        return asyncio.run(runner(raw))

    def run_with_exec(self, raw: str, procs, on_call=None):
        platform = self.make_platform()
        router = CommandRouter(platform)
        exec_mock = _ExecMock(procs, on_call=on_call)
        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=exec_mock,
        ):
            result = self.run_raw(router, raw)
        return result, exec_mock, platform


class TestGoldenSuccess(GoldenBase):
    def assert_case(self, raw, stdout, ok, message, argv_calls):
        result, exec_mock, _ = self.run_with_exec(raw, [_FakeProc(stdout=stdout)])
        self.assertEqual(result.ok, ok, (raw, _message(result)))
        self.assertEqual(_message(result), message)
        self.assertEqual(exec_mock.calls, argv_calls)
        for kwargs in exec_mock.kwargs:
            self.assertEqual(kwargs["stdout"], asyncio.subprocess.PIPE)
            self.assertEqual(kwargs["stderr"], asyncio.subprocess.PIPE)
            self.assertNotIn("shell", kwargs)

    def test_battery(self):
        self.assert_case(
            "battery",
            b'{"percentage": 77, "status": "DISCHARGING", '
            b'"temperature": 31.5, "health": "GOOD"}',
            True,
            "Battery: 77% (DISCHARGING) | Temp: 31.5°C | Health: GOOD",
            [["termux-battery-status"]],
        )

    def test_torch_on_off(self):
        self.assert_case(
            "torch on", b"", True, "Torch turned ON.", [["termux-torch", "on"]]
        )
        self.assert_case(
            "torch off", b"", True, "Torch turned OFF.", [["termux-torch", "off"]]
        )
        self.assert_case(
            "TORCH ON", b"", True, "Torch turned ON.", [["termux-torch", "on"]]
        )

    def test_clip_get(self):
        self.assert_case(
            "clip get",
            b"HeLLo Clip\n",
            True,
            "Clipboard: HeLLo Clip",
            [["termux-clipboard-get"]],
        )

    def test_clip_get_empty(self):
        self.assert_case(
            "clip get", b"", True, "Clipboard: ", [["termux-clipboard-get"]]
        )

    def test_clip_set(self):
        self.assert_case(
            "clip set HeLLo WoRLD",
            b"",
            True,
            "Clipboard set.",
            [["termux-clipboard-set", "HeLLo", "WoRLD"]],
        )

    def test_volume_get(self):
        self.assert_case(
            "volume",
            b'[{"stream": "Music", "volume": 7, "max_volume": 15}, '
            b'{"stream": "Notification", "volume": 5, "max_volume": 15}]',
            True,
            "music: 7/15\nnotification: 5/15",
            [["termux-volume"]],
        )

    def test_volume_set(self):
        self.assert_case(
            "volume music 7",
            b"{}",
            True,
            "Volume music set to 7.",
            [["termux-volume", "music", "7"]],
        )

    def test_volume_default_and_alias(self):
        self.assert_case(
            "volume 7",
            b"{}",
            True,
            "Volume music set to 7.",
            [["termux-volume", "music", "7"]],
        )
        self.assert_case(
            "volume media 5",
            b"{}",
            True,
            "Volume music set to 5.",
            [["termux-volume", "music", "5"]],
        )
        self.assert_case(
            "VOLUME MUSIC 9",
            b"{}",
            True,
            "Volume music set to 9.",
            [["termux-volume", "music", "9"]],
        )

    def test_brightness(self):
        self.assert_case(
            "brightness 128",
            b"{}",
            True,
            "Brightness set to 128.",
            [["termux-brightness", "128"]],
        )

    def test_vibrate(self):
        self.assert_case(
            "vibrate",
            b"{}",
            True,
            "Device vibrated for 1s.",
            [["termux-vibrate", "-d", "1000"]],
        )
        self.assert_case(
            "vibrate 3",
            b"{}",
            True,
            "Device vibrated for 3s.",
            [["termux-vibrate", "-d", "3000"]],
        )

    def test_toast_notify_say(self):
        self.assert_case(
            "toast HeLLo WoRLD",
            b"{}",
            True,
            "Toast shown.",
            [["termux-toast", "HeLLo", "WoRLD"]],
        )
        self.assert_case(
            "notify My Title",
            b"{}",
            True,
            "Notification shown.",
            [["termux-notification", "--content", "My Title"]],
        )
        self.assert_case(
            "say HeLLo WoRLD",
            b"{}",
            True,
            "Spoken.",
            [["termux-tts-speak", "HeLLo", "WoRLD"]],
        )

    def test_wifi(self):
        self.assert_case(
            "wifi",
            b'{"ssid": "MyNet", "rssi": -61, "frequency_mhz": 2412}',
            True,
            "Wi-Fi: MyNet  signal -61 dBm  2412 MHz",
            [["termux-wifi-connectioninfo"]],
        )

    def test_location(self):
        self.assert_case(
            "location",
            b'{"latitude": 1.25, "longitude": 2.5, '
            b'"altitude": 12.34, "accuracy": 5.67}',
            True,
            "Latitude: 1.25\nLongitude: 2.5\n"
            "Altitude: 12.3 m\nAccuracy: ±5.7 m",
            [["termux-location", "-p", "gps", "-r", "once"]],
        )

    def test_media_pause_resume_stop(self):
        self.assert_case(
            "media pause",
            b"Paused playback\n",
            True,
            "Media: Paused playback",
            [["termux-media-player", "pause"]],
        )
        self.assert_case(
            "media resume",
            b"Resumed playback\n",
            True,
            "Media: Resumed playback",
            [["termux-media-player", "play"]],
        )
        self.assert_case(
            "media stop",
            b"Stopped playback\n",
            True,
            "Media: Stopped playback",
            [["termux-media-player", "stop"]],
        )

    def test_listen(self):
        self.assert_case(
            "listen",
            b"  Hello there \n",
            True,
            "Heard: Hello there",
            [["termux-speech-to-text"]],
        )

    def test_dialog_answer_and_cancel(self):
        result, exec_mock, _ = self.run_with_exec(
            "dialog Test",
            [_FakeProc(stdout=b'{"code": -1, "text": "gg"}')],
        )
        self.assertTrue(result.ok)
        self.assertEqual(result.data, {"cancelled": False, "text": "gg"})
        self.assertEqual(_message(result), "Dialog: gg")
        self.assertEqual(exec_mock.calls, [["termux-dialog", "-t", "Test"]])

        result, exec_mock, _ = self.run_with_exec(
            "dialog Test",
            [_FakeProc(stdout=b'{"code": -2, "text": ""}')],
        )
        self.assertTrue(result.ok)
        self.assertEqual(result.data, {"cancelled": True, "text": ""})
        self.assertEqual(_message(result), "Dialog: Cancelled")
        self.assertEqual(exec_mock.calls, [["termux-dialog", "-t", "Test"]])

        self.assert_case(
            "dialog What is up?",
            b'{"code": -1, "text": "  Yes  "}',
            True,
            "Dialog: Yes",
            [["termux-dialog", "-t", "What is up?"]],
        )
        self.assert_case(
            "dialog What is up?",
            b'{"code": 0, "text": "ignored"}',
            True,
            "Dialog: Cancelled",
            [["termux-dialog", "-t", "What is up?"]],
        )

    def test_dialog_empty_ok_and_literal_cancelled_answer(self):
        result, exec_mock, _ = self.run_with_exec(
            "dialog Test",
            [_FakeProc(stdout=b'{"code": -1, "text": ""}')],
        )
        self.assertTrue(result.ok)
        self.assertEqual(result.data, {"cancelled": False, "text": ""})
        self.assertEqual(_message(result), "Dialog: (empty)")
        self.assertEqual(exec_mock.calls, [["termux-dialog", "-t", "Test"]])

        result, exec_mock, _ = self.run_with_exec(
            "dialog Test",
            [_FakeProc(stdout=b'{"code": -1, "text": "Cancelled"}')],
        )
        self.assertTrue(result.ok)
        self.assertEqual(result.data, {"cancelled": False, "text": "Cancelled"})
        self.assertEqual(_message(result), "Dialog: Cancelled")
        self.assertEqual(exec_mock.calls, [["termux-dialog", "-t", "Test"]])

    def test_dialog_120s_timeout(self):
        result, exec_mock, _ = self.run_with_exec(
            "dialog Test",
            [_FakeProc(timeout=True)],
        )
        self.assertFalse(result.ok)
        self.assertEqual(exec_mock.calls, [["termux-dialog", "-t", "Test"]])
        self.assertIn(
            "Termux:API command timed out after 120s: termux-dialog -t Test",
            _message(result),
        )

    def test_play_share_open(self):
        media_file = os.path.join(self.tmp, "song with spaces.mp3")
        with open(media_file, "wb") as fh:
            fh.write(b"audio")
        self.assert_case(
            f"play {media_file}",
            b"",
            True,
            "Playback ready.",
            [["termux-media-player", "play", media_file]],
        )
        self.assert_case(
            f"share {media_file}",
            b"",
            True,
            "File shared.",
            [["termux-share", media_file]],
        )
        self.assert_case(
            f"open {media_file}",
            b"",
            True,
            "File opened.",
            [["termux-open", media_file]],
        )

    def test_photo_back_and_front(self):
        def write_photo(args):
            if args[0] == "termux-camera-photo":
                with open(args[-1], "wb") as fh:
                    fh.write(b"fake-jpeg")

        for raw, cam_id in (("photo back", "0"), ("photo front", "1")):
            result, exec_mock, _ = self.run_with_exec(
                raw, [_FakeProc()], on_call=write_photo
            )
            self.assertTrue(result.ok)
            self.assertEqual(len(exec_mock.calls), 1)
            argv = exec_mock.calls[0]
            self.assertEqual(argv[:3], ["termux-camera-photo", "-c", cam_id])
            self.assertRegex(
                argv[3],
                re.escape(self.media_root)
                + r"/photo_\d{8}-\d{6}\.jpg$",
            )
            self.assertEqual(_message(result), f"Photo saved: {argv[3]}")

    def test_record_start_stop_and_exit(self):
        platform = self.make_platform()
        router = CommandRouter(platform)
        calls = []

        def fake_exec(*args, **kwargs):
            calls.append(list(args))
            if "-f" in args:
                return _FakeProc(
                    stdout=f"Recording started: {args[args.index('-f') + 1]}\n".encode()
                )
            return _FakeProc(stdout=b'{"isRecording": false}')

        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=fake_exec,
        ):
            start = self.run_raw(router, "record start")
            stop = self.run_raw(router, "record stop")
            stop_again = self.run_raw(router, "record stop")

        self.assertTrue(start.ok)
        start_message = _message(start)
        path = start_message.split("Recording started: ", 1)[1]
        self.assertEqual(start_message, f"Recording started: {path}")
        self.assertEqual(
            calls[0],
            [
                "termux-microphone-record",
                "-f",
                path,
                "-l",
                "300",
                "-e",
                "amr_nb",
                "-b",
                "12.2",
                "-r",
                "8000",
                "-c",
                "1",
            ],
        )
        self.assertTrue(stop.ok)
        self.assertEqual(_message(stop), f"Recording saved: {path}")
        self.assertEqual(calls[1], ["termux-microphone-record", "-q"])
        self.assertEqual(calls[2], ["termux-microphone-record", "-i"])
        self.assertTrue(stop_again.ok)
        self.assertEqual(_message(stop_again), "Recording stopped.")
        self.assertEqual(calls[3], ["termux-microphone-record", "-q"])
        self.assertEqual(calls[4], ["termux-microphone-record", "-i"])
        self.assertRegex(
            path,
            re.escape(self.media_root)
            + r"/recording_\d{8}-\d{6}\.amr$",
        )


class TestGoldenParseErrors(GoldenBase):
    CASES = [
        ("", "Empty command. Type /help to see available commands."),
        ("   ", "Empty command. Type /help to see available commands."),
        ("bogus", "Unknown command: 'bogus'. Type /help to see available commands."),
        ("help", "Unknown command: 'help'. Type /help to see available commands."),
        ("clear", "Unknown command: 'clear'. Type /help to see available commands."),
        ("exit", "Unknown command: 'exit'. Type /help to see available commands."),
        ("clip", "Usage: clip get | clip set <text>"),
        ("clip delete", "Usage: clip get | clip set <text>"),
        ("clip get extra", "Usage: clip get"),
        ("clip set", "Usage: clip set <text>"),
        ("clip set   ", "Usage: clip set <text>"),
        ("volume 1 2 3", "Usage: volume <stream> <level>"),
        ("volume loud", "Invalid volume level 'loud'. Must be an integer."),
        ("volume -1", "Volume level -1 must be >= 0."),
        (
            "volume foo 5",
            "Invalid stream 'foo'. Valid streams: "
            "alarm, music, notification, ring, system, call",
        ),
        ("volume music loud", "Invalid volume level 'loud'. Must be an integer."),
        ("volume music -1", "Volume level -1 must be >= 0."),
        ("brightness", "Usage: brightness <0-255>"),
        ("brightness 1 2", "Usage: brightness <0-255>"),
        ("brightness abc", "Invalid brightness 'abc'. Must be 0-255."),
        ("brightness -1", "Brightness -1 must be between 0 and 255."),
        ("brightness 256", "Brightness 256 must be between 0 and 255."),
        ("wifi extra", "Usage: wifi"),
        ("location extra", "Usage: location"),
        ("vibrate 1 2", "Usage: vibrate [seconds]"),
        ("vibrate abc", "Invalid vibrate duration 'abc'. Must be 1-10 seconds."),
        ("vibrate 0", "Vibrate duration 0 must be between 1 and 10 seconds."),
        ("vibrate 11", "Vibrate duration 11 must be between 1 and 10 seconds."),
        ("toast", "Usage: toast <text>"),
        ("notify", "Usage: notify <text>"),
        ("say", "Usage: say <text>"),
        ("battery extra", "Usage: battery"),
        ("torch", "Usage: torch on | torch off"),
        ("torch toggle", "Usage: torch on | torch off"),
        ("torch on extra", "Usage: torch on | torch off"),
        ("photo", "Usage: photo front | photo back"),
        ("photo side", "Usage: photo front | photo back"),
        ("record", "Usage: record start | record stop"),
        ("record pause", "Usage: record start | record stop"),
        ("play", "Usage: play <file>"),
        (
            "play pause",
            "Usage: play <file> | media pause | media resume | media stop",
        ),
        (
            "play stop foo",
            "Usage: play <file> | media pause | media resume | media stop",
        ),
        ("media", "Usage: media pause | media resume | media stop"),
        ("media foo", "Usage: media pause | media resume | media stop"),
        ("media pause extra", "Usage: media pause (no file needed)"),
        ("media resume extra", "Usage: media resume (no file needed)"),
        ("media stop extra", "Usage: media stop (no file needed)"),
        ("listen extra", "Usage: listen"),
        ("share", "Usage: share <file>"),
        ("open", "Usage: open <file>"),
        ("dialog", "Usage: dialog <question>"),
    ]

    def test_usage_and_parse_errors(self):
        for raw, expected in self.CASES:
            with self.subTest(raw=raw):
                result, exec_mock, _ = self.run_with_exec(
                    raw, [_FakeProc(stdout=b"{}")]
                )
                self.assertFalse(result.ok)
                self.assertEqual(_message(result), expected)
                self.assertEqual(exec_mock.calls, [])


class TestGoldenPlatformErrors(GoldenBase):
    def assert_platform_failure(self, raw, tool):
        result, exec_mock, _ = self.run_with_exec(
            raw,
            [_FakeProc(stderr=b"boom\n", returncode=1)],
        )
        self.assertFalse(result.ok)
        self.assertEqual(
            _message(result),
            f"Termux:API command failed (1): {tool}\nboom",
        )
        self.assertTrue(exec_mock.calls)
        return exec_mock

    def test_command_failure_for_every_command(self):
        cases = [
            ("battery", "termux-battery-status"),
            ("torch on", "termux-torch"),
            ("clip get", "termux-clipboard-get"),
            ("clip set Hi", "termux-clipboard-set"),
            ("volume", "termux-volume"),
            ("volume music 7", "termux-volume"),
            ("brightness 128", "termux-brightness"),
            ("vibrate", "termux-vibrate"),
            ("toast Hi", "termux-toast"),
            ("notify Hi", "termux-notification"),
            ("say Hi", "termux-tts-speak"),
            ("wifi", "termux-wifi-connectioninfo"),
            ("location", "termux-location"),
            ("photo back", "termux-camera-photo"),
            ("record start", "termux-microphone-record"),
            ("record stop", "termux-microphone-record"),
            ("media pause", "termux-media-player"),
            ("media resume", "termux-media-player"),
            ("media stop", "termux-media-player"),
            ("listen", "termux-speech-to-text"),
            ("share /tmp/x", "termux-share"),
            ("open /tmp/x", "termux-open"),
            ("dialog Q", "termux-dialog"),
        ]
        for raw, tool in cases:
            with self.subTest(raw=raw):
                exec_mock = self.assert_platform_failure(raw, tool)
                if raw == "record stop":
                    self.assertEqual(
                        exec_mock.calls, [["termux-microphone-record", "-q"]]
                    )
                elif raw == "record start":
                    argv = exec_mock.calls[0]
                    self.assertEqual(argv[:2], ["termux-microphone-record", "-f"])
                    self.assertEqual(
                        argv[3:],
                        ["-l", "300", "-e", "amr_nb", "-b", "12.2",
                         "-r", "8000", "-c", "1"],
                    )
                elif raw == "photo back":
                    argv = exec_mock.calls[0]
                    self.assertEqual(argv[:3], ["termux-camera-photo", "-c", "0"])
                    self.assertRegex(
                        argv[3], re.escape(self.media_root)
                        + r"/photo_\d{8}-\d{6}\.jpg$"
                    )

    def test_nonzero_uses_stdout_when_stderr_empty(self):
        result, _, _ = self.run_with_exec(
            "brightness 128",
            [_FakeProc(stdout=b"stdout detail\n", stderr=b"", returncode=2)],
        )
        self.assertFalse(result.ok)
        self.assertEqual(
            _message(result),
            "Termux:API command failed (2): termux-brightness\nstdout detail",
        )

    def test_invalid_json(self):
        result, _, _ = self.run_with_exec(
            "battery", [_FakeProc(stdout=b"{not json")]
        )
        self.assertFalse(result.ok)
        self.assertEqual(
            _message(result),
            "Termux:API returned invalid JSON from termux-battery-status: "
            "'{not json'",
        )

    def test_json_error_key(self):
        result, _, _ = self.run_with_exec(
            "brightness 128",
            [_FakeProc(stdout=b'{"error": "Need WRITE_SETTINGS permission"}')],
        )
        self.assertFalse(result.ok)
        self.assertEqual(
            _message(result),
            "Termux:API error from termux-brightness: "
            "Need WRITE_SETTINGS permission",
        )

    def test_missing_tools(self):
        platform = self.make_platform()
        platform._missing_tools = ["termux-battery-status"]
        router = CommandRouter(platform)
        exec_mock = _ExecMock([_FakeProc()])
        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=exec_mock,
        ):
            result = self.run_raw(router, "battery")
        self.assertFalse(result.ok)
        self.assertEqual(
            _message(result),
            "Termux:API tooling is not available on this device.\n"
            "Install both:\n"
            "  1. The Termux:API Android app (from F-Droid or GitHub), and\n"
            "  2. The termux-api package inside Termux: pkg install termux-api\n\n"
            "Missing binaries: termux-battery-status",
        )
        self.assertEqual(exec_mock.calls, [])

    def test_timeouts_keep_exact_values(self):
        cases = [
            ("battery", "termux-battery-status", "10"),
            ("say Hi", "termux-tts-speak Hi", "10"),
            ("location", "termux-location -p gps -r once", "15"),
            ("listen", "termux-speech-to-text", "30"),
            ("dialog Q", "termux-dialog -t Q", "120"),
            ("photo back", "termux-camera-photo", "30"),
            ("record start", "termux-microphone-record", "10"),
        ]
        for raw, command_prefix, seconds in cases:
            with self.subTest(raw=raw):
                result, exec_mock, _ = self.run_with_exec(
                    raw, [_FakeProc(timeout=True)]
                )
                self.assertFalse(result.ok)
                msg = _message(result)
                self.assertIn(
                    f"Termux:API command timed out after {seconds}s: ",
                    msg,
                )
                self.assertIn(command_prefix, msg)
                self.assertIn("termux-api package", msg)
                self.assertIn("Termux:API Android app", msg)

    def test_photo_missing_or_empty_file_error(self):
        result, exec_mock, _ = self.run_with_exec("photo back", [_FakeProc()])
        self.assertFalse(result.ok)
        path = exec_mock.calls[0][3]
        self.assertEqual(
            _message(result),
            f"Photo saved to {path} but file is empty or missing",
        )

    def test_record_stop_still_active(self):
        platform = self.make_platform()
        router = CommandRouter(platform)
        calls = []

        def fake_exec(*args, **kwargs):
            calls.append(list(args))
            if "-f" in args:
                return _FakeProc(stdout=b"")
            if "-i" in args:
                return _FakeProc(stdout=b'{"isRecording": true}')
            return _FakeProc(stdout=b"")

        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=fake_exec,
        ):
            start = self.run_raw(router, "record start")
            result = self.run_raw(router, "record stop")
        self.assertTrue(start.ok)
        self.assertFalse(result.ok)
        self.assertEqual(
            _message(result), "Recording stop failed: recording still active"
        )

    def test_play_missing_file(self):
        missing = os.path.join(self.tmp, "missing.mp3")
        result, exec_mock, _ = self.run_with_exec("play " + missing, [_FakeProc()])
        self.assertFalse(result.ok)
        self.assertEqual(_message(result), f"File not found: {missing}")
        self.assertEqual(exec_mock.calls, [])


if __name__ == "__main__":
    unittest.main()
