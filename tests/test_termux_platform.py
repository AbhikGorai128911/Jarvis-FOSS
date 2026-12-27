"""Unit tests for TermuxPlatform without real hardware (offline)."""

import asyncio
import os
import tempfile
import unittest
from unittest.mock import patch, call

from jarvis_foss.core.router import CommandRouter
from jarvis_foss.platforms.base import MissingTermuxAPIError, PlatformError
from jarvis_foss.platforms.termux import TermuxPlatform


def run(coro):
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


class _FakeProc:
    def __init__(self, stdout=b"", stderr=b"", returncode=0, timeout=False):
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode
        self.timeout = timeout
        self.killed = False
        self.waited = False

    async def communicate(self):
        if self.timeout:
            raise asyncio.TimeoutError()
        return self.stdout, self.stderr

    async def wait(self):
        self.waited = True

    def kill(self):
        self.killed = True


def _platform_with_tools():
    """Build a TermuxPlatform pretending the Termux:API binaries exist."""
    with patch(
        "jarvis_foss.platforms.termux.shutil.which",
        return_value="/data/data/com.termux/files/usr/bin/termux-battery-status",
    ):
        return TermuxPlatform()


class TestTermuxPlatformArgs(unittest.TestCase):
    """Test that TermuxPlatform calls the correct subprocess argv for each command."""

    def _make_platform(self):
        with patch(
            "jarvis_foss.platforms.termux.shutil.which",
            return_value="/data/data/com.termux/files/usr/bin/termux-battery-status",
        ):
            return TermuxPlatform()

    def _call_method_capture_argv(self, method, platform, *args, **kwargs):
        """Call an async method and capture the exact argv passed to create_subprocess_exec.

        Returns the argv list (e.g. ['termux-battery-status']).
        """
        captured_argv_list = []

        def mock_factory(*inner_args, **inner_kwargs):
            # Store the exact argv passed (as a list of strings)
            captured_argv_list.append([a for a in inner_args if isinstance(a, str)])
            # Return a fake proc
            proc = _FakeProc(stdout=b"", stderr=b"", returncode=0)
            return proc

        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=mock_factory,
        ):
            # Run the async method
            asyncio.run(method(platform, *args, **kwargs))

        # Return the last call's argv (for methods that make multiple calls,
        # the caller can check captured_argv_list for all calls)
        if captured_argv_list:
            return captured_argv_list[-1]
        return []

    def _call_method_capture_argv_list(self, method, platform, *args, **kwargs):
        """Call an async method and capture ALL argv passed to create_subprocess_exec.

        Returns a list of argv lists (one per call).
        """
        captured_argv_list = []

        def mock_factory(*inner_args, **inner_kwargs):
            # Store the exact argv passed (as a list of strings)
            captured_argv_list.append([a for a in inner_args if isinstance(a, str)])
            # Return a fake proc
            proc = _FakeProc(stdout=b"", stderr=b"", returncode=0)
            return proc

        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=mock_factory,
        ):
            # Run the async method
            asyncio.run(method(platform, *args, **kwargs))

        return captured_argv_list

    # --- battery ---
    def test_get_battery_argv(self):
        platform = self._make_platform()
        argv = self._call_method_capture_argv(TermuxPlatform.get_battery, platform)
        self.assertEqual(argv, ["termux-battery-status"])

    # --- torch ---
    def test_set_torch_on_argv(self):
        platform = self._make_platform()
        argv = self._call_method_capture_argv(TermuxPlatform.set_torch, platform, True)
        self.assertEqual(argv, ["termux-torch", "on"])

    def test_set_torch_off_argv(self):
        platform = self._make_platform()
        argv = self._call_method_capture_argv(TermuxPlatform.set_torch, platform, False)
        self.assertEqual(argv, ["termux-torch", "off"])

    # --- clip ---
    def test_get_clipboard_argv(self):
        platform = self._make_platform()
        argv = self._call_method_capture_argv(TermuxPlatform.get_clipboard, platform)
        self.assertEqual(argv, ["termux-clipboard-get"])

    def test_set_clipboard_argv(self):
        platform = self._make_platform()
        # set_clipboard splits on spaces: *text.split()
        argv = self._call_method_capture_argv(TermuxPlatform.set_clipboard, platform, "Hello World")
        self.assertEqual(argv, ["termux-clipboard-set", "Hello", "World"])

    # --- volume ---
    def test_get_volume_argv(self):
        platform = self._make_platform()
        argv = self._call_method_capture_argv(TermuxPlatform.get_volume, platform)
        self.assertEqual(argv, ["termux-volume"])

    def test_set_volume_argv(self):
        platform = self._make_platform()
        argv = self._call_method_capture_argv(TermuxPlatform.set_volume, platform, "music", 7)
        self.assertEqual(argv, ["termux-volume", "music", "7"])

    # --- brightness ---
    def test_set_brightness_argv(self):
        platform = self._make_platform()
        argv = self._call_method_capture_argv(TermuxPlatform.set_brightness, platform, 128)
        self.assertEqual(argv, ["termux-brightness", "128"])

    # --- vibrate ---
    def test_vibrate_argv(self):
        platform = self._make_platform()
        argv = self._call_method_capture_argv(TermuxPlatform.vibrate, platform, 1)
        self.assertEqual(argv, ["termux-vibrate", "-d", "1000"])

    # --- toast ---
    def test_toast_argv(self):
        platform = self._make_platform()
        argv = self._call_method_capture_argv(TermuxPlatform.toast, platform, "Hello World")
        self.assertEqual(argv, ["termux-toast", "Hello", "World"])

    # --- notify ---
    def test_notify_argv(self):
        platform = self._make_platform()
        argv = self._call_method_capture_argv(TermuxPlatform.notify, platform, "My Title")
        self.assertEqual(argv, ["termux-notification", "--content", "My Title"])

    # --- say ---
    def test_speak_argv(self):
        platform = self._make_platform()
        argv = self._call_method_capture_argv(TermuxPlatform.speak, platform, "Hello World")
        self.assertEqual(argv, ["termux-tts-speak", "Hello", "World"])

    # --- wifi ---
    def test_get_wifi_argv(self):
        platform = self._make_platform()
        argv = self._call_method_capture_argv(TermuxPlatform.get_wifi, platform)
        self.assertEqual(argv, ["termux-wifi-connectioninfo"])

    # --- location (slow) ---
    def test_get_location_argv(self):
        platform = self._make_platform()
        argv = self._call_method_capture_argv(TermuxPlatform.get_location, platform)
        self.assertEqual(argv, ["termux-location", "-p", "gps", "-r", "once"])

    # --- photo ---
    def test_take_photo_argv(self):
        platform = self._make_platform()
        captured = []

        def mock_factory(*inner_args, **inner_kwargs):
            argv = [a for a in inner_args if isinstance(a, str)]
            captured.append(argv)
            # Simulate the camera writing the photo file.
            with open(inner_args[-1], "wb") as fh:
                fh.write(b"fake-jpeg")
            return _FakeProc(stdout=b"", stderr=b"", returncode=0)

        with tempfile.TemporaryDirectory() as tmp, patch(
            "jarvis_foss.platforms.termux._MEDIA_ROOT", tmp
        ), patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=mock_factory,
        ):
            asyncio.run(platform.take_photo("back"))

        argv = captured[-1]
        # Should start with termux-camera-photo and include -c and camera id
        self.assertTrue(argv[0].startswith("termux-camera-photo"))
        self.assertIn("-c", argv)
        idx = argv.index("-c")
        self.assertEqual(argv[idx + 1], "0")

    # --- record start ---
    def test_record_start_argv(self):
        platform = self._make_platform()
        argv = self._call_method_capture_argv(TermuxPlatform.record_audio, platform, "start")
        self.assertTrue(argv[0].startswith("termux-microphone-record"))
        # Check key flags exist
        self.assertIn("-f", argv)
        self.assertIn("-l", argv)
        self.assertIn("-e", argv)
        self.assertIn("amr_nb", argv)
        self.assertIn("-r", argv)
        self.assertIn("8000", argv)
        self.assertIn("-c", argv)
        self.assertIn("1", argv)

    # --- record stop ---
    def test_record_stop_argv(self):
        platform = self._make_platform()
        argv_list = self._call_method_capture_argv_list(TermuxPlatform.record_audio, platform, "stop")
        # record_audio makes two calls: first -q, then -i to confirm stopped
        # Check the last call has -i
        last_argv = argv_list[-1]
        self.assertTrue(last_argv[0].startswith("termux-microphone-record"))
        self.assertIn("-i", last_argv)

    # --- play media ---
    def test_play_file_argv(self):
        platform = self._make_platform()
        existing = os.path.abspath(__file__)
        argv = self._call_method_capture_argv(TermuxPlatform.play_media, platform, existing, "play")
        self.assertEqual(argv, ["termux-media-player", "play", existing])

    def test_play_pause_argv(self):
        platform = self._make_platform()
        argv = self._call_method_capture_argv(TermuxPlatform.play_media, platform, None, "pause")
        self.assertEqual(argv, ["termux-media-player", "pause"])

    def test_play_resume_argv(self):
        platform = self._make_platform()
        argv = self._call_method_capture_argv(TermuxPlatform.play_media, platform, None, "resume")
        self.assertEqual(argv, ["termux-media-player", "resume"])

    def test_play_stop_argv(self):
        platform = self._make_platform()
        argv = self._call_method_capture_argv(TermuxPlatform.play_media, platform, None, "stop")
        self.assertEqual(argv, ["termux-media-player", "stop"])

    # --- speech to text ---
    def test_speech_to_text_argv(self):
        platform = self._make_platform()
        argv = self._call_method_capture_argv(TermuxPlatform.speech_to_text, platform)
        self.assertEqual(argv, ["termux-speech-to-text"])

    # --- share ---
    def test_share_file_argv(self):
        platform = self._make_platform()
        argv = self._call_method_capture_argv(TermuxPlatform.share_file, platform, "/sdcard/file.txt")
        self.assertEqual(argv, ["termux-share", "/sdcard/file.txt"])

    # --- open ---
    def test_open_file_argv(self):
        platform = self._make_platform()
        argv = self._call_method_capture_argv(TermuxPlatform.open_file, platform, "/sdcard/file.txt")
        self.assertEqual(argv, ["termux-open", "/sdcard/file.txt"])

    # --- dialog ---
    def test_show_dialog_argv(self):
        platform = self._make_platform()
        argv = self._call_method_capture_argv(TermuxPlatform.show_dialog, platform, "question")
        self.assertTrue(argv[0].startswith("termux-dialog"))
        self.assertIn("-t", argv)


class TestTermuxPlatform(unittest.TestCase):
    """Original tests (unchanged)."""

    def test_missing_command_raises_clear_error(self):
        with patch(
            "jarvis_foss.platforms.termux.shutil.which",
            return_value=None,
        ):
            platform = TermuxPlatform()
            self.assertTrue(platform._missing_tools)
            with self.assertRaises(MissingTermuxAPIError) as ctx:
                run(platform.get_battery())
            text = str(ctx.exception)
            self.assertIn("termux-api", text)
            self.assertIn("Termux:API", text)

    def test_timeout_kills_subprocess_and_mentions_both(self):
        proc = _FakeProc(timeout=True)
        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            return_value=proc,
        ):
            platform = _platform_with_tools()
            with self.assertRaises(MissingTermuxAPIError) as ctx:
                run(platform.get_battery())
            self.assertTrue(proc.killed, "subprocess must be killed on timeout")
            self.assertTrue(proc.waited)
            text = str(ctx.exception)
            self.assertIn("termux-api", text)
            self.assertIn("Termux:API", text)

    def test_bad_json_raises_platform_error(self):
        proc = _FakeProc(stdout=b"{not valid json", returncode=0)
        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            return_value=proc,
        ):
            platform = _platform_with_tools()
            with self.assertRaises(PlatformError) as ctx:
                run(platform.get_battery())
            self.assertIn("invalid JSON", str(ctx.exception))

    def test_json_error_key_raises_platform_error(self):
        """Termux:API returning {"error": ...} with exit 0 must raise PlatformError."""
        proc = _FakeProc(
            stdout=b'{"error": "Need WRITE_SETTINGS permission"}', returncode=0
        )
        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            return_value=proc,
        ):
            platform = _platform_with_tools()
            with self.assertRaises(PlatformError) as ctx:
                run(platform.set_brightness(128))
            self.assertIn("Need WRITE_SETTINGS permission", str(ctx.exception))

    def test_nonzero_returncode_raises_platform_error(self):
        proc = _FakeProc(stdout=b"", stderr=b"permission denied", returncode=1)
        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            return_value=proc,
        ):
            platform = _platform_with_tools()
            with self.assertRaises(PlatformError):
                run(platform.get_battery())


class TestRecordAudioRouter(unittest.TestCase):
    """Exercise `record start|stop` through the router with mocked subprocesses only."""

    def _make_platform(self):
        with patch(
            "jarvis_foss.platforms.termux.shutil.which",
            return_value="/data/data/com.termux/files/usr/bin/termux-microphone-record",
        ):
            return TermuxPlatform()

    def test_record_start_message_uses_start_path(self):
        platform = self._make_platform()
        router = CommandRouter(platform)
        calls = []

        async def fake_exec(*args, **kwargs):
            calls.append(list(args))
            if "-f" in args:
                path = args[args.index("-f") + 1]
                return _FakeProc(
                    stdout=(
                        f"Recording started: {path} \nMax Duration: 05:00\n"
                    ).encode()
                )
            return _FakeProc(stdout=b"{}")

        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=fake_exec,
        ):
            result = asyncio.run(router.execute_raw("record start"))

        self.assertTrue(result.ok, result.message)
        self.assertEqual(len(calls), 1)
        start_argv = calls[0]
        self.assertEqual(start_argv[0], "termux-microphone-record")
        self.assertIn("-f", start_argv)
        path = start_argv[start_argv.index("-f") + 1]
        self.assertEqual(result.message, f"Recording started: {path}")
        self.assertTrue(platform.is_recording)

    def test_record_stop_reports_file_started_and_does_not_build_new_name(self):
        platform = self._make_platform()
        router = CommandRouter(platform)
        calls = []

        async def fake_exec(*args, **kwargs):
            calls.append(list(args))
            if "-f" in args:
                path = args[args.index("-f") + 1]
                return _FakeProc(
                    stdout=(
                        f"Recording started: {path} \nMax Duration: 05:00\n"
                    ).encode()
                )
            if "-i" in args:
                return _FakeProc(stdout=b'{"isRecording": false}\n')
            if "-q" in args:
                return _FakeProc(stdout=b"")
            return _FakeProc(stdout=b"{}")

        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=fake_exec,
        ):
            start_result = asyncio.run(router.execute_raw("record start"))
            stop_result = asyncio.run(router.execute_raw("record stop"))

        self.assertTrue(start_result.ok, start_result.message)
        self.assertTrue(stop_result.ok, stop_result.message)
        start_path = calls[0][calls[0].index("-f") + 1]
        self.assertEqual(start_result.message, f"Recording started: {start_path}")
        self.assertEqual(stop_result.message, f"Recording saved: {start_path}")
        self.assertEqual(calls[1], ["termux-microphone-record", "-q"])
        self.assertEqual(calls[2], ["termux-microphone-record", "-i"])
        self.assertFalse(platform.is_recording)

    def test_record_stop_fails_when_still_recording(self):
        platform = self._make_platform()
        router = CommandRouter(platform)

        async def fake_exec(*args, **kwargs):
            if "-f" in args:
                path = args[args.index("-f") + 1]
                return _FakeProc(stdout=f"Recording started: {path}\n".encode())
            if "-i" in args:
                return _FakeProc(stdout=b'{"isRecording": true}')
            return _FakeProc(stdout=b"")

        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=fake_exec,
        ):
            asyncio.run(router.execute_raw("record start"))
            result = asyncio.run(router.execute_raw("record stop"))

        self.assertFalse(result.ok)
        self.assertIn("still active", result.message)

    def test_app_exit_stops_active_recording(self):
        from jarvis_foss.tui.app import JarvisApp

        platform = self._make_platform()
        router = CommandRouter(platform)
        calls = []

        async def fake_exec(*args, **kwargs):
            calls.append(list(args))
            if "-f" in args:
                path = args[args.index("-f") + 1]
                return _FakeProc(stdout=f"Recording started: {path}\n".encode())
            if "-i" in args:
                return _FakeProc(stdout=b'{"isRecording": false}')
            return _FakeProc(stdout=b"")

        async def scenario():
            with patch(
                "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
                side_effect=fake_exec,
            ):
                start = await router.execute_raw("record start")
                self.assertTrue(start.ok, start.message)
                app = JarvisApp(platform=platform)
                await app.on_unmount()

        asyncio.run(scenario())
        self.assertIn(["termux-microphone-record", "-q"], calls)
        self.assertFalse(platform.is_recording)


if __name__ == "__main__":
    unittest.main()
