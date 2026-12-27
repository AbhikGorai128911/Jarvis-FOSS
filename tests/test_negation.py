"""Negation handling tests from typed text to the real TermuxPlatform.

Only ``asyncio.create_subprocess_exec`` is mocked. A request containing
"not" must do nothing, while the literal text inside ``say``, ``toast``,
``notify`` and ``clipboard`` payloads must be left untouched.
"""

from __future__ import annotations

import unittest
from unittest.mock import patch

from jarvis_foss.core.parser import ParseError, parse_command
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


class TestNegation(unittest.IsolatedAsyncioTestCase):
    async def run_command(self, raw: str, stdout: bytes = b"{}"):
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

    async def test_not_is_negation_for_every_intent(self) -> None:
        phrases = (
            "can you please not turn off wifi",
            "can you please not check the battery",
            "can you please not turn off the torch",
            "can you please not set the volume to 50",
            "can you please not set brightness to 128",
            "can you please not vibrate",
            "can you please not show a toast saying hi",
            "can you please not notify me",
            "can you please not say hello",
            "can you please not copy secret text to clipboard",
            "can you please not clip get",
            "can you please not show wifi info",
            "can you please not show camera info",
            "can you please not show audio info",
            "can you please not list sensors",
            "can you please not show network status",
            "can you please not show my location",
            "can you please not take a photo",
            "can you please not record audio",
            "can you please not play music",
            "can you please not pause music",
            "can you please not listen to me",
            "can you please not share notes.txt",
            "can you please not open notes.txt",
            "can you please not ask me a question",
            "can you please not turn on the wakelock",
            "can you please not use fingerprint",
            "can you please not scan README.md",
            "can you please not pick a file",
            "can you please not show my contacts",
            "can you please not find Alice in my contacts",
            "not turn off the wifi",
        )
        for phrase in phrases:
            with self.subTest(phrase=phrase):
                with self.assertRaises(ParseError) as cm:
                    parse_command(phrase)
                self.assertEqual(cm.exception.code, "noop")

                response, calls = await self.run_command(phrase)
                self.assertFalse(response.ok)
                self.assertEqual(response.message, "Okay, doing nothing.")
                self.assertEqual(calls, [])

    async def test_not_inside_say_toast_notify_clipboard_payloads(self) -> None:
        cases = (
            (
                "say not now",
                "speech.say",
                {"text": "not now"},
                ["termux-tts-speak", "not", "now"],
            ),
            (
                "please say don't stop",
                "speech.say",
                {"text": "don't stop"},
                ["termux-tts-speak", "don't", "stop"],
            ),
            (
                "toast not working",
                "toast.show",
                {"text": "not working"},
                ["termux-toast", "not", "working"],
            ),
            (
                "can you toast not working",
                "toast.show",
                {"text": "not working"},
                ["termux-toast", "not", "working"],
            ),
            (
                "show a toast saying not now",
                "toast.show",
                {"text": "not now"},
                ["termux-toast", "not", "now"],
            ),
            (
                "clip set not now",
                "clipboard.set",
                {"text": "not now"},
                ["termux-clipboard-set", "not", "now"],
            ),
            (
                "can you copy not now to clipboard",
                "clipboard.set",
                {"text": "not now"},
                ["termux-clipboard-set", "not", "now"],
            ),
            (
                "notify me Don't stop",
                "notification.show",
                {"text": "Don't stop"},
                ["termux-notification", "--content", "Don't stop"],
            ),
        )
        for phrase, intent, args, expected_argv in cases:
            with self.subTest(phrase=phrase):
                request = parse_command(phrase)
                self.assertEqual(request.intent, intent)
                self.assertEqual(request.args, args)

                response, calls = await self.run_command(phrase)
                self.assertTrue(response.ok, response.message)
                self.assertEqual(response.intent, intent)
                self.assertEqual(calls, [expected_argv])

    def test_notify_payload_with_not_does_not_become_noop(self) -> None:
        request = parse_command("notify me Do not forget")
        self.assertEqual(request.intent, "notification.show")
        self.assertEqual(request.args, {"text": "Do not forget"})


if __name__ == "__main__":
    unittest.main()
