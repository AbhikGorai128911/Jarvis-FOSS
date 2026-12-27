"""Multi-line conversation tests for follow-ups and typo matching.

Only ``asyncio.create_subprocess_exec`` is mocked; the parser, session,
router and real ``TermuxPlatform`` all run unchanged.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from unittest.mock import patch

from jarvis_foss.core.parser import parse_command
from jarvis_foss.core.router import CommandRouter
from jarvis_foss.platforms.termux import TermuxPlatform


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


class TestSmartFollowUpTypoPipeline(unittest.IsolatedAsyncioTestCase):
    async def test_followups_volume_brightness_torch(self) -> None:
        platform = _real_platform()
        router = CommandRouter(platform)
        calls: list[list[str]] = []

        def fake_exec(*args, **kwargs):
            calls.append([str(arg) for arg in args])
            return _FakeProc()

        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=fake_exec,
        ):
            first = await router.execute_raw("set the volume")
            self.assertEqual(first.message, "What volume level?")
            self.assertEqual(calls, [])

            answer = await router.execute_raw("8")
            self.assertTrue(answer.ok, answer.message)
            self.assertEqual(answer.message, "Volume music set to 8.")
            self.assertEqual(calls, [["termux-volume", "music", "8"]])

            calls.clear()
            first = await router.execute_raw("set brightness")
            self.assertEqual(first.message, "What brightness (0-255)?")
            self.assertEqual(calls, [])

            answer = await router.execute_raw("half")
            self.assertTrue(answer.ok, answer.message)
            self.assertEqual(answer.message, "Brightness set to 128.")
            self.assertEqual(calls, [["termux-brightness", "128"]])

            calls.clear()
            first = await router.execute_raw("turn the torch")
            self.assertEqual(first.message, "On or off?")
            self.assertEqual(calls, [])

            answer = await router.execute_raw("on")
            self.assertTrue(answer.ok, answer.message)
            self.assertEqual(answer.message, "Torch turned ON.")
            self.assertEqual(calls, [["termux-torch", "on"]])

    async def test_followup_cancel_drops_question(self) -> None:
        platform = _real_platform()
        router = CommandRouter(platform)
        calls: list[list[str]] = []

        def fake_exec(*args, **kwargs):
            calls.append([str(arg) for arg in args])
            return _FakeProc()

        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=fake_exec,
        ):
            prompt = await router.execute_raw("set the volume")
            self.assertEqual(prompt.message, "What volume level?")
            cancelled = await router.execute_raw("cancel")
            self.assertEqual(cancelled.message, "Cancelled.")
            self.assertEqual(calls, [])

            # The dropped answer must not run as a command.
            response = await router.execute_raw("8")
            self.assertFalse(response.ok)
            self.assertEqual(calls, [])

            await router.execute_raw("set brightness")
            cancelled = await router.execute_raw("never mind")
            self.assertEqual(cancelled.message, "Cancelled.")
            response = await router.execute_raw("128")
            self.assertFalse(response.ok)
            self.assertEqual(calls, [])

    async def test_followup_other_command_drops_question_and_runs(self) -> None:
        platform = _real_platform()
        router = CommandRouter(platform)
        calls: list[list[str]] = []

        def fake_exec(*args, **kwargs):
            argv = [str(arg) for arg in args]
            calls.append(argv)
            if argv == ["termux-battery-status"]:
                return _FakeProc(
                    b'{"percentage": 85, "status": "CHARGING"}'
                )
            return _FakeProc()

        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=fake_exec,
        ):
            await router.execute_raw("turn the torch")
            response = await router.execute_raw("battery")
            self.assertTrue(response.ok, response.message)
            self.assertEqual(calls, [["termux-battery-status"]])

            # Pending torch question was dropped, so "on" is not an answer.
            response = await router.execute_raw("on")
            self.assertFalse(response.ok)
            self.assertEqual(calls, [["termux-battery-status"]])

    async def test_clear_session_drops_pending_question(self) -> None:
        platform = _real_platform()
        router = CommandRouter(platform)
        calls: list[list[str]] = []

        def fake_exec(*args, **kwargs):
            calls.append([str(arg) for arg in args])
            return _FakeProc()

        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=fake_exec,
        ):
            await router.execute_raw("set brightness")
            router.clear_session()
            response = await router.execute_raw("128")
            self.assertFalse(response.ok)
            self.assertEqual(calls, [])

    async def test_direct_typo_torch_runs_immediately(self) -> None:
        platform = _real_platform()
        router = CommandRouter(platform)
        calls: list[list[str]] = []

        def fake_exec(*args, **kwargs):
            calls.append([str(arg) for arg in args])
            return _FakeProc()

        request = parse_command("can the toech be turned off")
        self.assertEqual(request.intent, "torch.set")
        self.assertIs(request.args["enabled"], False)
        self.assertEqual(request.source["match"], "fuzzy")

        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=fake_exec,
        ):
            response = await router.execute_raw("can the toech be turned off")
        self.assertTrue(response.ok, response.message)
        self.assertEqual(response.message, "Torch turned OFF.")
        self.assertEqual(calls, [["termux-torch", "off"]])

    async def test_direct_typo_media_runs_immediately(self) -> None:
        platform = _real_platform()
        router = CommandRouter(platform)
        calls: list[list[str]] = []

        def fake_exec(*args, **kwargs):
            calls.append([str(arg) for arg in args])
            return _FakeProc(b"Paused playback\n")

        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=fake_exec,
        ):
            response = await router.execute_raw("medai pause")
        self.assertTrue(response.ok, response.message)
        self.assertEqual(response.intent, "media.pause")
        self.assertEqual(calls, [["termux-media-player", "pause"]])

    async def test_typo_confirmation_camera_runs_only_after_yes(self) -> None:
        platform = _real_platform()
        router = CommandRouter(platform)
        calls: list[list[str]] = []
        tmp = tempfile.mkdtemp()
        self.addCleanup(
            lambda: __import__("shutil").rmtree(tmp, ignore_errors=True)
        )

        def fake_exec(*args, **kwargs):
            argv = [str(arg) for arg in args]
            calls.append(argv)
            if argv and argv[0] == "termux-camera-photo":
                with open(argv[-1], "wb") as handle:
                    handle.write(b"fake-jpeg")
                return _FakeProc(b"")
            return _FakeProc()

        with patch(
            "jarvis_foss.platforms.termux._MEDIA_ROOT",
            os.path.join(tmp, "media"),
        ), patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=fake_exec,
        ):
            prompt = await router.execute_raw("take a selfei")
            self.assertEqual(prompt.message, "Did you mean: take a selfie?")
            self.assertEqual(calls, [])

            response = await router.execute_raw("yes")
            self.assertTrue(response.ok, response.message)
            self.assertEqual(len(calls), 1)
            argv = calls[0]
            self.assertEqual(
                argv[:3], ["termux-camera-photo", "-c", "1"]
            )
            self.assertRegex(
                argv[3], r"photo_\d{8}-\d{6}\.jpg$"
            )

    async def test_typo_confirmation_no_does_not_run_camera(self) -> None:
        platform = _real_platform()
        router = CommandRouter(platform)
        calls: list[list[str]] = []

        def fake_exec(*args, **kwargs):
            calls.append([str(arg) for arg in args])
            return _FakeProc()

        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=fake_exec,
        ):
            prompt = await router.execute_raw("take a selfei")
            self.assertIn("Did you mean:", prompt.message)
            self.assertEqual(calls, [])
            cancelled = await router.execute_raw("no")
            self.assertTrue(cancelled.ok)
            self.assertEqual(calls, [])

    async def test_typo_confirmation_clipboard_waits_for_yes(self) -> None:
        platform = _real_platform()
        router = CommandRouter(platform)
        calls: list[list[str]] = []

        def fake_exec(*args, **kwargs):
            calls.append([str(arg) for arg in args])
            return _FakeProc(b"clip-text")

        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=fake_exec,
        ):
            prompt = await router.execute_raw("what is in my clipbaord")
            self.assertIn("Did you mean:", prompt.message)
            self.assertEqual(calls, [])

            response = await router.execute_raw("yes")
            self.assertTrue(response.ok, response.message)
            self.assertEqual(calls, [["termux-clipboard-get"]])

    async def test_typo_negation_runs_nothing(self) -> None:
        platform = _real_platform()
        router = CommandRouter(platform)
        calls: list[list[str]] = []

        def fake_exec(*args, **kwargs):
            calls.append([str(arg) for arg in args])
            return _FakeProc()

        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=fake_exec,
        ):
            for phrase in (
                "don't turn on the toech",
                "never set the volum to 8",
            ):
                with self.subTest(phrase=phrase):
                    response = await router.execute_raw(phrase)
                    self.assertFalse(response.ok)
                    self.assertEqual(
                        response.message, "Okay, doing nothing."
                    )
                    self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
