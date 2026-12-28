"""Smart torch parsing from typed text through router and real TermuxPlatform.

Only ``asyncio.create_subprocess_exec`` is mocked; the parser, router and
TermuxPlatform are the real implementations.
"""

from __future__ import annotations

import asyncio
import unittest
from unittest.mock import patch

from jarvis_foss.core.parser import ParseError, parse_command
from jarvis_foss.core.router import CommandRouter
from jarvis_foss.platforms.termux import TermuxPlatform


class _FakeProc:
    def __init__(self) -> None:
        self.stdout = b"{}"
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


class TestSmartTorchPipeline(unittest.IsolatedAsyncioTestCase):
    async def run_phrase(self, phrase: str):
        platform = _real_platform()
        router = CommandRouter(platform)
        argv_calls: list[list[str]] = []

        def fake_exec(*args, **kwargs):
            argv_calls.append([str(arg) for arg in args])
            return _FakeProc()

        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=fake_exec,
        ):
            response = await router.execute_raw(phrase)
        return response, argv_calls

    async def test_must_work_phrases(self) -> None:
        cases = (
            ("please turn the flashlight on", True, "termux-torch", "on"),
            ("switch off the light", False, "termux-torch", "off"),
            ("can you turn on my torch?", True, "termux-torch", "on"),
            ("turn the flash off", False, "termux-torch", "off"),
            ("turn on the flash", True, "termux-torch", "on"),
            ("flash off", False, "termux-torch", "off"),
            ("turn on flash light", True, "termux-torch", "on"),
        )
        for phrase, enabled, tool, state in cases:
            with self.subTest(phrase=phrase):
                req = parse_command(phrase)
                self.assertEqual(req.intent, "torch.set")
                self.assertIs(req.args["enabled"], enabled)
                self.assertEqual(req.source["match"], "smart")

                response, argv_calls = await self.run_phrase(phrase)
                self.assertTrue(response.ok, response.message)
                self.assertEqual(response.intent, "torch.set")
                self.assertEqual(argv_calls, [[tool, state]])

    async def test_must_not_run_phrases(self) -> None:
        cases = (
            (
                "don't turn off the torch",
                "noop",
                "Okay, doing nothing.",
            ),
            (
                "don't turn on the flash",
                "noop",
                "Okay, doing nothing.",
            ),
            (
                "never turn off the flash",
                "noop",
                "Okay, doing nothing.",
            ),
            (
                "is the torch on?",
                "query_torch",
                "I can't check the torch state.",
            ),
            (
                "turn on the light bulb",
                "unknown_request",
                "Unknown command: 'turn'. Type /help to see available commands.",
            ),
            (
                "torch on off",
                "invalid_argument",
                "Usage: torch on | torch off",
            ),
        )
        for phrase, code, message in cases:
            with self.subTest(phrase=phrase):
                with self.assertRaises(ParseError) as cm:
                    parse_command(phrase)
                self.assertEqual(cm.exception.code, code)
                self.assertEqual(str(cm.exception), message)

                response, argv_calls = await self.run_phrase(phrase)
                self.assertFalse(response.ok)
                self.assertEqual(response.error["message"], message)
                self.assertEqual(argv_calls, [])


if __name__ == "__main__":
    unittest.main()
