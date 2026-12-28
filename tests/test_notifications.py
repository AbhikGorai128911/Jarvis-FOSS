"""Tests for the notifications command from typed text to TermuxPlatform.

Only ``asyncio.create_subprocess_exec`` is mocked; parsing, routing and the
real ``TermuxPlatform`` run unchanged. All notification content is made-up
test data, asserted on screen (response.message) only - it is never written
to logs or files.
"""

from __future__ import annotations

import asyncio
import json
import unittest
from unittest.mock import patch

from jarvis_foss.core.parser import ParseError, parse_command
from jarvis_foss.core.router import CommandRouter
from jarvis_foss.platforms.termux import TermuxPlatform
from jarvis_foss.tui.screens import HELP_TEXT

LIST_PHRASES = (
    "notifications",
    "show my notifications",
    "read my notifications",
    "any new notifications?",
)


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


def _real_platform() -> TermuxPlatform:
    platform = TermuxPlatform()
    platform._missing_tools = []
    return platform


class TestNotificationsArgv(unittest.TestCase):
    """The real TermuxPlatform must call exactly ["termux-notification-list"]."""

    def test_list_notifications_argv(self):
        platform = _real_platform()
        captured = []

        def mock_factory(*inner_args, **inner_kwargs):
            captured.append([str(a) for a in inner_args])
            return _FakeProc(stdout=b"[]")

        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=mock_factory,
        ):
            run(platform.list_notifications())

        self.assertEqual(captured, [["termux-notification-list"]])


class TestNotificationsPipeline(unittest.IsolatedAsyncioTestCase):
    async def run_command(self, raw: str, stdout: bytes = b"[]"):
        platform = _real_platform()
        router = CommandRouter(platform)
        calls: list[list[str]] = []

        def fake_exec(*args, **kwargs):
            calls.append([str(arg) for arg in args])
            return _FakeProc(stdout=stdout)

        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=fake_exec,
        ):
            response = await router.execute_raw(raw)
        return response, calls

    async def test_list_phrases(self):
        payload = json.dumps(
            [
                {
                    "id": "1",
                    "key": "key-1",
                    "packageName": "com.whatsapp",
                    "tag": "tag-1",
                    "group": "group-1",
                    "title": "Dinner tonight",
                    "content": "Are you coming to dinner?",
                    "when": "1703800000000",
                },
                {
                    "id": "2",
                    "packageName": "com.google.android.gm",
                    "title": "Re: Hello",
                    "content": "See you soon",
                    "when": "1703799000000",
                },
            ]
        ).encode()
        expected = (
            "Notifications (2):\n"
            "\n"
            "WhatsApp\n"
            "Title: Dinner tonight\n"
            "Content: Are you coming to dinner?\n"
            "When: 1703800000000\n"
            "\n"
            "Gmail\n"
            "Title: Re: Hello\n"
            "Content: See you soon\n"
            "When: 1703799000000"
        )
        for raw in LIST_PHRASES:
            with self.subTest(raw=raw):
                response, calls = await self.run_command(raw, payload)
                self.assertTrue(response.ok, response.message)
                self.assertEqual(response.intent, "notifications.list")
                self.assertEqual(calls, [["termux-notification-list"]])
                expected_match = "exact" if raw == "notifications" else "smart"
                self.assertEqual(
                    parse_command(raw).source["match"], expected_match
                )
                self.assertEqual(response.message, expected)
                self.assertNotIn("…", response.message)
                for line in response.message.splitlines():
                    self.assertLessEqual(len(line), 40, repr(line))
                self.assertEqual(
                    response.data,
                    {
                        "notifications": [
                            {
                                "app": "WhatsApp",
                                "title": "Dinner tonight",
                                "content": "Are you coming to dinner?",
                                "when": "1703800000000",
                            },
                            {
                                "app": "Gmail",
                                "title": "Re: Hello",
                                "content": "See you soon",
                                "when": "1703799000000",
                            },
                        ]
                    },
                )

    async def test_empty_entries_are_skipped(self):
        payload = json.dumps(
            [
                {"id": "1", "packageName": "com.whatsapp"},
                {"id": "2", "title": "", "content": ""},
                {
                    "id": "3",
                    "packageName": "com.termux",
                    "title": "Only title",
                },
                {"id": "4", "content": "Only content"},
            ]
        ).encode()
        response, calls = await self.run_command("notifications", payload)
        self.assertTrue(response.ok, response.message)
        self.assertEqual(calls, [["termux-notification-list"]])
        self.assertEqual(
            response.message,
            "Notifications (2):\n\nTermux\nTitle: Only title\n\nUnknown\nContent: Only content",
        )
        self.assertEqual(
            response.data,
            {
                "notifications": [
                    {
                        "app": "Termux",
                        "title": "Only title",
                        "content": "",
                        "when": None,
                    },
                    {
                        "app": "Unknown",
                        "title": "",
                        "content": "Only content",
                        "when": None,
                    },
                ]
            },
        )

    async def test_no_notifications_left(self):
        for stdout in (b"[]", b"[{}]", b'[{"id": "1"}]'):
            with self.subTest(stdout=stdout):
                response, calls = await self.run_command("notifications", stdout)
                self.assertTrue(response.ok, response.message)
                self.assertEqual(response.message, "No notifications.")
                self.assertEqual(calls, [["termux-notification-list"]])

    async def test_long_lines_wrapped_not_truncated(self):
        long_content = (
            "This is a very long notification message that definitely "
            "exceeds forty columns"
        )
        payload = json.dumps(
            [
                {
                    "packageName": "com.whatsapp",
                    "title": "Dinner tonight",
                    "content": long_content,
                    "when": "1703800000000",
                }
            ]
        ).encode()
        response, calls = await self.run_command(
            "show my notifications", payload
        )
        self.assertTrue(response.ok, response.message)
        self.assertEqual(calls, [["termux-notification-list"]])
        self.assertNotIn("…", response.message)
        self.assertIn("This is a very long", response.message)
        self.assertIn("notification message that definitely", response.message)
        self.assertIn("exceeds forty columns", response.message)
        for line in response.message.splitlines():
            self.assertLessEqual(len(line), 40, repr(line))

    async def test_app_name_fallback_last_part_capitalised(self):
        payload = json.dumps(
            [
                {
                    "packageName": "com.lostf1sh.pixelplayeross",
                    "title": "Track",
                    "content": "Playing",
                },
                {
                    "packageName": "com.miui.securitycenter",
                    "title": "Scan",
                    "content": "Done",
                },
                {"packageName": "com.example.android", "title": "X", "content": "Y"},
                {"packageName": "com.foo.app", "title": "A", "content": "B"},
                {"title": "No package", "content": "Z"},
            ]
        ).encode()
        response, calls = await self.run_command("notifications", payload)
        self.assertTrue(response.ok, response.message)
        self.assertEqual(calls, [["termux-notification-list"]])
        self.assertEqual(
            response.message,
            "Notifications (5):\n"
            "\n"
            "Pixelplayeross\n"
            "Title: Track\n"
            "Content: Playing\n"
            "\n"
            "Security\n"
            "Title: Scan\n"
            "Content: Done\n"
            "\n"
            "Example\n"
            "Title: X\n"
            "Content: Y\n"
            "\n"
            "Foo\n"
            "Title: A\n"
            "Content: B\n"
            "\n"
            "Unknown\n"
            "Title: No package\n"
            "Content: Z",
        )
        self.assertEqual(
            response.data,
            {
                "notifications": [
                    {
                        "app": "Pixelplayeross",
                        "title": "Track",
                        "content": "Playing",
                        "when": None,
                    },
                    {
                        "app": "Security",
                        "title": "Scan",
                        "content": "Done",
                        "when": None,
                    },
                    {
                        "app": "Example",
                        "title": "X",
                        "content": "Y",
                        "when": None,
                    },
                    {
                        "app": "Foo",
                        "title": "A",
                        "content": "B",
                        "when": None,
                    },
                    {
                        "app": "Unknown",
                        "title": "No package",
                        "content": "Z",
                        "when": None,
                    },
                ]
            },
        )

    async def test_when_fake_date_or_missing_omits_when_line(self):
        payload = json.dumps(
            [
                {
                    "packageName": "com.whatsapp",
                    "title": "Old",
                    "content": "msg",
                    "when": "1970-01-01T00:00:00Z",
                },
                {"packageName": "com.whatsapp", "title": "Missing", "content": "msg"},
                {
                    "packageName": "com.whatsapp",
                    "title": "Empty",
                    "content": "msg",
                    "when": "",
                },
                {
                    "packageName": "com.whatsapp",
                    "title": "Real",
                    "content": "msg",
                    "when": "1703800000000",
                },
            ]
        ).encode()
        response, calls = await self.run_command("notifications", payload)
        self.assertTrue(response.ok, response.message)
        self.assertEqual(calls, [["termux-notification-list"]])
        self.assertEqual(
            response.message,
            "Notifications (4):\n"
            "\n"
            "WhatsApp\n"
            "Title: Old\n"
            "Content: msg\n"
            "\n"
            "WhatsApp\n"
            "Title: Missing\n"
            "Content: msg\n"
            "\n"
            "WhatsApp\n"
            "Title: Empty\n"
            "Content: msg\n"
            "\n"
            "WhatsApp\n"
            "Title: Real\n"
            "Content: msg\n"
            "When: 1703800000000",
        )
        self.assertEqual(
            response.data,
            {
                "notifications": [
                    {
                        "app": "WhatsApp",
                        "title": "Old",
                        "content": "msg",
                        "when": None,
                    },
                    {
                        "app": "WhatsApp",
                        "title": "Missing",
                        "content": "msg",
                        "when": None,
                    },
                    {
                        "app": "WhatsApp",
                        "title": "Empty",
                        "content": "msg",
                        "when": None,
                    },
                    {
                        "app": "WhatsApp",
                        "title": "Real",
                        "content": "msg",
                        "when": "1703800000000",
                    },
                ]
            },
        )

    async def test_dont_show_my_notifications_runs_nothing(self):
        with self.assertRaises(ParseError):
            parse_command("don't show my notifications")
        response, calls = await self.run_command(
            "don't show my notifications", b"[]"
        )
        self.assertFalse(response.ok, response.message)
        self.assertEqual(response.message, "Okay, doing nothing.")
        self.assertEqual(calls, [])

    async def test_clear_and_delete_notifications_do_not_list(self):
        for raw in ("clear notifications", "delete notifications"):
            with self.subTest(raw=raw):
                response, calls = await self.run_command(raw, b"[]")
                self.assertFalse(response.ok, response.message)
                self.assertEqual(calls, [])
                self.assertIn("Unknown command", response.message)

    async def test_bad_json_shows_clear_error(self):
        response, calls = await self.run_command(
            "notifications", b"{not valid json"
        )
        self.assertFalse(response.ok, response.message)
        self.assertEqual(calls, [["termux-notification-list"]])
        self.assertIn("invalid JSON", response.message)
        self.assertIn("termux-notification-list", response.message)

    async def test_timeout_shows_clear_error_and_kills_proc(self):
        proc = _FakeProc(timeout=True)
        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            return_value=proc,
        ):
            response = await CommandRouter(_real_platform()).execute_raw(
                "notifications"
            )
        self.assertFalse(response.ok, response.message)
        self.assertTrue(proc.killed, "subprocess must be killed on timeout")
        self.assertTrue(proc.waited)
        self.assertIn("timed out", response.message)
        self.assertIn("termux-notification-list", response.message)

    async def test_permission_denied_shows_clear_error(self):
        proc = _FakeProc(
            stdout=b"", stderr=b"permission denied", returncode=1
        )
        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            return_value=proc,
        ):
            response = await CommandRouter(_real_platform()).execute_raw(
                "notifications"
            )
        self.assertFalse(response.ok, response.message)
        self.assertEqual(
            response.message,
            "Termux:API command failed (1): termux-notification-list\n"
            "permission denied",
        )

    async def test_help_line_fits_40_columns(self):
        self.assertIn("  notifications   List notifications", HELP_TEXT)
        for line in HELP_TEXT.splitlines():
            self.assertLessEqual(len(line), 40, repr(line))

    async def test_notification_singular_lists(self):
        """No text after 'notification' -> list (argv termux-notification-list)."""
        payload = b"[]"
        for raw in (
            "notification",
            "show my notification",
            "show notification",
            "read my notification",
            "any new notification?",
        ):
            with self.subTest(raw=raw):
                response, calls = await self.run_command(raw, payload)
                self.assertTrue(response.ok, response.message)
                self.assertEqual(response.intent, "notifications.list")
                self.assertEqual(calls, [["termux-notification-list"]])
                self.assertEqual(response.message, "No notifications.")

    async def test_notification_with_text_creates(self):
        """Text after 'notification' -> create (argv termux-notification --content ...)."""
        for raw in (
            "notification lunch time",
            "show notification lunch time",
        ):
            with self.subTest(raw=raw):
                response, calls = await self.run_command(
                    raw, b'{"id": "1"}'
                )
                self.assertTrue(response.ok, response.message)
                self.assertEqual(response.intent, "notification.show")
                self.assertEqual(
                    calls,
                    [["termux-notification", "--content", "lunch time"]],
                )

    async def test_notify_creates(self):
        response, calls = await self.run_command(
            "notify lunch time", b'{"id": "1"}'
        )
        self.assertTrue(response.ok, response.message)
        self.assertEqual(response.intent, "notification.show")
        self.assertEqual(
            calls,
            [["termux-notification", "--content", "lunch time"]],
        )

    async def test_show_a_notification_saying_creates(self):
        response, calls = await self.run_command(
            "show a notification saying lunch time", b'{"id": "1"}'
        )
        self.assertTrue(response.ok, response.message)
        self.assertEqual(response.intent, "notification.show")
        self.assertEqual(
            calls,
            [["termux-notification", "--content", "lunch time"]],
        )

    async def test_dont_show_my_notification_runs_nothing(self):
        with self.assertRaises(ParseError):
            parse_command("don't show my notification")
        response, calls = await self.run_command(
            "don't show my notification", b"[]"
        )
        self.assertFalse(response.ok, response.message)
        self.assertEqual(response.message, "Okay, doing nothing.")
        self.assertEqual(calls, [])

    async def test_clear_notification_runs_nothing(self):
        response, calls = await self.run_command("clear notification", b"[]")
        self.assertFalse(response.ok, response.message)
        self.assertEqual(calls, [])
        self.assertIn("Unknown command", response.message)


if __name__ == "__main__":
    unittest.main()
