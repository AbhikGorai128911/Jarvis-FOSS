"""Smart payload parser pipeline tests for text, clipboard and file commands.

Only ``asyncio.create_subprocess_exec`` is mocked; parsing, routing and the
real TermuxPlatform run unchanged. File intents use real temporary files.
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
NEW_PAYLOAD_INTENTS = (
    "toast.show",
    "notification.show",
    "speech.say",
    "clipboard.get",
    "clipboard.set",
    "file.share",
    "file.open",
    "media.play",
    "dialog.ask",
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


class TestSmartPayloadPipeline(unittest.IsolatedAsyncioTestCase):
    async def run_phrase(self, phrase: str):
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
            response = await router.execute_raw(phrase)
        return response, calls

    async def test_at_least_ten_phrases_per_new_intent(self) -> None:
        phrases = json.loads((DATA_DIR / "phrases.json").read_text())
        counts: dict[str, int] = {}
        for entry in phrases:
            counts[entry["intent"]] = counts.get(entry["intent"], 0) + 1
        for intent in NEW_PAYLOAD_INTENTS:
            self.assertGreaterEqual(counts.get(intent, 0), 10, intent)

    async def test_json_phrases_pipeline(self) -> None:
        phrases = json.loads((DATA_DIR / "phrases.json").read_text())
        for entry in phrases:
            if entry["intent"] not in NEW_PAYLOAD_INTENTS:
                continue
            with self.subTest(text=entry["text"]):
                request = parse_command(entry["text"])
                self.assertEqual(request.intent, entry["intent"])
                self.assertEqual(request.source["match"], "smart")
                response, calls = await self.run_phrase(entry["text"])
                self.assertTrue(response.ok, response.message)
                self.assertEqual(response.intent, entry["intent"])
                self.assertEqual(calls, entry["argv"])

    async def test_must_not_pipeline(self) -> None:
        entries = json.loads((DATA_DIR / "must_not.json").read_text())
        for entry in entries:
            with self.subTest(text=entry["text"]):
                with self.assertRaises(ParseError) as cm:
                    parse_command(entry["text"])
                response, calls = await self.run_phrase(entry["text"])
                self.assertFalse(response.ok)
                self.assertEqual(calls, [])
                if entry["reason"] == "negation":
                    self.assertEqual(cm.exception.code, "noop")
                    self.assertEqual(response.message, "Okay, doing nothing.")

    async def test_payload_preserves_original_text(self) -> None:
        cases = (
            (
                'show a toast saying "  HeLLo   World!  "',
                "toast.show",
                "text",
                "  HeLLo   World!  ",
                ["termux-toast", "HeLLo", "World!"],
            ),
            (
                "notify me Don't stop 🎉",
                "notification.show",
                "text",
                "Don't stop 🎉",
                ["termux-notification", "--content", "Don't stop 🎉"],
            ),
            (
                "please say don't stop",
                "speech.say",
                "text",
                "don't stop",
                ["termux-tts-speak", "don't", "stop"],
            ),
            (
                "ask me What's  your name?!",
                "dialog.ask",
                "question",
                "What's  your name?!",
                ["termux-dialog", "-t", "What's  your name?!"],
            ),
            (
                "copy '  Keep   This!  ' to clipboard",
                "clipboard.set",
                "text",
                "  Keep   This!  ",
                ["termux-clipboard-set", "Keep", "This!"],
            ),
        )
        for phrase, intent, arg, expected, argv in cases:
            with self.subTest(text=phrase):
                request = parse_command(phrase)
                self.assertEqual(request.intent, intent)
                self.assertEqual(request.args[arg], expected)
                response, calls = await self.run_phrase(phrase)
                self.assertTrue(response.ok, response.message)
                self.assertEqual(calls, [argv])

    async def test_quotes_removed_only_at_outer_edges(self) -> None:
        cases = (
            ('please say "Hello, World!"', "speech.say", "text",
             "Hello, World!", ["termux-tts-speak", "Hello,", "World!"]),
            ("please say 'He said \"hi\"'", "speech.say", "text",
             'He said "hi"', ["termux-tts-speak", "He", "said", '"hi"']),
            ('notify me "Quoted notice"', "notification.show", "text",
             "Quoted notice", ["termux-notification", "--content",
                               "Quoted notice"]),
        )
        for phrase, intent, arg, expected, argv in cases:
            with self.subTest(text=phrase):
                request = parse_command(phrase)
                self.assertEqual(request.intent, intent)
                self.assertEqual(request.args[arg], expected)
                response, calls = await self.run_phrase(phrase)
                self.assertTrue(response.ok, response.message)
                self.assertEqual(calls, [argv])

    async def test_payload_may_contain_other_command_words(self) -> None:
        cases = (
            (
                "show a toast saying torch on",
                "toast.show",
                "text",
                "torch on",
                ["termux-toast", "torch", "on"],
            ),
            (
                "notify me pause the music",
                "notification.show",
                "text",
                "pause the music",
                ["termux-notification", "--content", "pause the music"],
            ),
            (
                "ask me turn off the torch",
                "dialog.ask",
                "question",
                "turn off the torch",
                ["termux-dialog", "-t", "turn off the torch"],
            ),
            (
                "please say please",
                "speech.say",
                "text",
                "please",
                ["termux-tts-speak", "please"],
            ),
            (
                "copy please to clipboard",
                "clipboard.set",
                "text",
                "please",
                ["termux-clipboard-set", "please"],
            ),
        )
        for phrase, intent, arg, expected, argv in cases:
            with self.subTest(text=phrase):
                request = parse_command(phrase)
                self.assertEqual(request.intent, intent)
                self.assertEqual(request.args[arg], expected)
                response, calls = await self.run_phrase(phrase)
                self.assertTrue(response.ok, response.message)
                self.assertEqual(calls, [argv])

    async def test_negation_only_before_payload(self) -> None:
        allowed = (
            ("please say don't stop", ["termux-tts-speak", "don't", "stop"]),
            (
                "show a toast saying never stop",
                ["termux-toast", "never", "stop"],
            ),
            (
                "notify me Don't stop",
                ["termux-notification", "--content", "Don't stop"],
            ),
            ("ask me don't stop", ["termux-dialog", "-t", "don't stop"]),
            (
                "copy don't stop to clipboard",
                ["termux-clipboard-set", "don't", "stop"],
            ),
        )
        for phrase, argv in allowed:
            with self.subTest(text=phrase):
                response, calls = await self.run_phrase(phrase)
                self.assertTrue(response.ok, response.message)
                self.assertEqual(calls, [argv])

        blocked = (
            "don't copy this to clipboard",
            "do not say hello",
            "never show a toast saying hi",
            "don't notify me hello",
            "never ask me anything",
            "don't play README.md",
            "do not share README.md",
            "never open README.md",
        )
        for phrase in blocked:
            with self.subTest(text=phrase):
                with self.assertRaises(ParseError) as cm:
                    parse_command(phrase)
                self.assertEqual(cm.exception.code, "noop")
                response, calls = await self.run_phrase(phrase)
                self.assertFalse(response.ok)
                self.assertEqual(calls, [])
                self.assertEqual(response.message, "Okay, doing nothing.")

    async def test_missing_payload_or_file_runs_nothing(self) -> None:
        phrases = (
            "please say",
            "show a toast saying",
            "show a toast",
            "notify me",
            "copy to clipboard",
            'copy "" to clipboard',
            "ask me",
            "ask me a question",
            "please play",
            "please share",
            "please open",
            'please play ""',
            "copy this",
        )
        for phrase in phrases:
            with self.subTest(text=phrase):
                with self.assertRaises(ParseError):
                    parse_command(phrase)
                response, calls = await self.run_phrase(phrase)
                self.assertFalse(response.ok)
                self.assertEqual(calls, [])

    async def test_clipboard_query_and_set(self) -> None:
        for phrase in (
            "what's in my clipboard",
            "what is in my clipboard",
            "what's on the clipboard",
        ):
            with self.subTest(text=phrase):
                request = parse_command(phrase)
                self.assertEqual(request.intent, "clipboard.get")
                self.assertEqual(request.args, {})
                self.assertEqual(request.source["match"], "smart")
                response, calls = await self.run_phrase(phrase)
                self.assertTrue(response.ok, response.message)
                self.assertEqual(calls, [["termux-clipboard-get"]])

        request = parse_command("copy Clipboard Text to clipboard")
        self.assertEqual(request.intent, "clipboard.set")
        self.assertEqual(request.args, {"text": "Clipboard Text"})
        response, calls = await self.run_phrase(
            "copy Clipboard Text to clipboard"
        )
        self.assertTrue(response.ok, response.message)
        self.assertEqual(
            calls,
            [["termux-clipboard-set", "Clipboard", "Text"]],
        )

    async def test_file_paths_with_spaces_apostrophes_and_emoji(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "Don't Stop 🎵.txt")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("data")

            cases = (
                (
                    f'please play "{path}"',
                    [["termux-media-player", "play", path]],
                ),
                (
                    f"please share '{path}'",
                    [["termux-share", path]],
                ),
                (
                    f"please open {path}",
                    [["termux-open", path]],
                ),
            )
            for phrase, expected in cases:
                with self.subTest(text=phrase):
                    request = parse_command(phrase)
                    self.assertEqual(request.args["path"], path)
                    response, calls = await self.run_phrase(phrase)
                    self.assertTrue(response.ok, response.message)
                    self.assertEqual(calls, expected)

    async def test_exact_commands_stay_exact(self) -> None:
        cases = (
            ("toast Hello World", "toast.show", {"text": "Hello World"}),
            ("notify My Title", "notification.show", {"text": "My Title"}),
            ("say HeLLo", "speech.say", {"text": "HeLLo"}),
            ("clip set HeLLo WoRLD", "clipboard.set",
             {"text": "HeLLo WoRLD"}),
            ("clip get", "clipboard.get", {}),
            ("play README.md", "media.play", {"path": "README.md"}),
            ("share README.md", "file.share", {"path": "README.md"}),
            ("open README.md", "file.open", {"path": "README.md"}),
            ("dialog What is up?", "dialog.ask",
             {"question": "What is up?"}),
        )
        for raw, intent, args in cases:
            with self.subTest(text=raw):
                request = parse_command(raw)
                self.assertEqual(request.intent, intent)
                self.assertEqual(request.args, args)
                self.assertEqual(request.source["match"], "exact")


if __name__ == "__main__":
    unittest.main()
