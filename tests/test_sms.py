"""SMS command tests from typed text to the real TermuxPlatform.

Only ``asyncio.create_subprocess_exec`` is mocked. All contact names,
numbers and messages in this file are made up. Contact data and messages
must never be logged, saved, or placed in ``/debug`` request output.
"""

from __future__ import annotations

import asyncio
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from jarvis_foss.core.parser import ParseError, format_sms_message, parse_command
from jarvis_foss.core.router import CommandRouter
from jarvis_foss.platforms.base import PlatformError
from jarvis_foss.platforms.termux import TermuxPlatform
from jarvis_foss.tui.screens import HELP_TEXT

ROOT = Path(__file__).parent.parent

FAKE_CONTACTS = [
    {"name": "Fake Mom", "number": "555-0100"},
    {"name": "Fake Dad", "number": "555-0101"},
]
FAKE_CONTACTS_JSON = json.dumps(FAKE_CONTACTS).encode()
SUCCESS_LINE = "SMS to Fake Mom handed to phone. Check Messages."


class _FakeProc:
    def __init__(
        self,
        stdout: bytes = b"",
        stderr: bytes = b"",
        returncode: int = 0,
        timeout: bool = False,
    ) -> None:
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode
        self.timeout = timeout
        self.stdin_data: bytes | None = None
        self.killed = False
        self.waited = False

    async def communicate(self, input: bytes | None = None):
        self.stdin_data = input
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


class TestSms(unittest.IsolatedAsyncioTestCase):
    def make_runner(
        self,
        contacts: list[dict[str, str]] | None = None,
        *,
        sms_stdout: bytes = b"",
        sms_stderr: bytes = b"",
        sms_returncode: int = 0,
        sms_timeout: bool = False,
    ):
        platform = _real_platform()
        router = CommandRouter(platform)
        contacts_json = (
            FAKE_CONTACTS_JSON
            if contacts is None
            else json.dumps(contacts).encode()
        )
        calls: list[list[str]] = []
        kwargs_list: list[dict] = []
        procs: list[_FakeProc] = []

        def fake_exec(*args, **kwargs):
            argv = [str(arg) for arg in args]
            calls.append(argv)
            kwargs_list.append(dict(kwargs))
            proc = _FakeProc()
            if argv and argv[0] == "termux-contact-list":
                proc.stdout = contacts_json
            elif argv and argv[0] == "termux-sms-send":
                proc.stdout = sms_stdout
                proc.stderr = sms_stderr
                proc.returncode = sms_returncode
                proc.timeout = sms_timeout
            procs.append(proc)
            return proc

        patcher = patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=fake_exec,
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        return router, calls, kwargs_list, procs

    def test_parse_sms_phrases_keep_target_only_in_args(self) -> None:
        phrases = (
            ("sms mom that i will be late", "mom"),
            ("sms mom i will be late", "mom"),
            ("text mom saying i will be late", "mom"),
            ("text mom i will be late", "mom"),
            ("send sms to mom saying i will be late", "mom"),
            ("send text to mom saying i will be late", "mom"),
            ("send a text message to mom saying i will be late", "mom"),
            ("please sms mom that i will be late", "mom"),
            ("sms 555-0100 that i will be late", "555-0100"),
            ("text +1 (555) 010-0100 saying i will be late", "+1 (555) 010-0100"),
            ("sms Fake Mom i will be late", "Fake Mom"),
        )
        for phrase, expected_target in phrases:
            with self.subTest(phrase=phrase):
                request = parse_command(phrase)
                self.assertEqual(request.intent, "sms.request")
                self.assertEqual(request.args, {"target": expected_target})
                self.assertEqual(request.source["text"], "sms")
                debug_json = json.dumps(request.to_dict(), ensure_ascii=False)
                self.assertNotIn("I will be late", debug_json)
                self.assertNotIn("saying", debug_json)
                self.assertNotIn("that", debug_json)

    def test_format_sms_message_preserves_everything_else(self) -> None:
        cases = (
            ("that i will be late", "I will be late"),
            ("saying i will be late", "I will be late"),
            ("that i will be   late!! 😊 LoVe YOU", "I will be   late!! 😊 LoVe YOU"),
            ("don't call me", "Don't call me"),
            ("say hi, i am here", "Say hi, I am here"),
            ("🎉 hello i am late", "🎉 Hello I am late"),
            ("123 i am late", "123 I am late"),
            ("", ""),
        )
        for raw, expected in cases:
            with self.subTest(raw=raw):
                self.assertEqual(format_sms_message(raw), expected)

    async def test_every_phrasing_prompts_then_yes_sends_exactly(self) -> None:
        phrases = (
            "sms mom that i will be late",
            "sms mom i will be late",
            "text mom saying i will be late",
            "text mom i will be late",
            "send sms to mom saying i will be late",
            "send a text to mom saying i will be late",
            "please sms mom that i will be late",
            "can you text mom saying i will be late",
        )
        for phrase in phrases:
            with self.subTest(phrase=phrase):
                router, calls, kwargs_list, procs = self.make_runner()
                prompt = await router.execute_raw(phrase)
                self.assertTrue(prompt.ok, prompt.message)
                self.assertEqual(
                    prompt.message,
                    'Send SMS to Fake Mom (555-0100) saying "I will be late"?',
                )
                # Looking up contacts is the only subprocess before yes.
                self.assertEqual(calls, [["termux-contact-list"]])
                self.assertFalse(
                    any(argv[0] == "termux-sms-send" for argv in calls)
                )

                # Contact details and message never reach the request/debug.
                request = router.last_request
                self.assertIsNotNone(request)
                debug_json = json.dumps(
                    request.to_dict(), ensure_ascii=False
                )
                self.assertNotIn("Fake Mom", debug_json)
                self.assertNotIn("555-0100", debug_json)
                self.assertNotIn("I will be late", debug_json)

                result = await router.execute_raw("yes")
                self.assertTrue(result.ok, result.message)
                self.assertEqual(
                    result.message,
                    "SMS to Fake Mom handed to phone. Check Messages.",
                )
                self.assertEqual(
                    calls,
                    [
                        ["termux-contact-list"],
                        ["termux-sms-send", "-n", "+5550100"],
                        [
                            "termux-notification",
                            "--content",
                            SUCCESS_LINE + "\nI will be late",
                        ],
                    ],
                )
                sms_index = 1
                self.assertEqual(procs[sms_index].stdin_data, b"I will be late")
                self.assertFalse(
                    procs[sms_index].stdin_data.endswith(b"\n")
                )
                kwargs = kwargs_list[sms_index]
                self.assertEqual(kwargs["stdin"], asyncio.subprocess.PIPE)
                self.assertEqual(kwargs["stdout"], asyncio.subprocess.PIPE)
                self.assertEqual(kwargs["stderr"], asyncio.subprocess.PIPE)
                self.assertNotIn("shell", kwargs)

    async def test_only_yes_or_y_sends_anything_else_cancels(self) -> None:
        answers = (
            "no",
            "nope",
            "yeah",
            "yes please",
            "yep",
            "sms mom hi",
            "1",
            "",
            "not yes",
        )
        for answer in answers:
            with self.subTest(answer=answer):
                router, calls, _kwargs, _procs = self.make_runner()
                prompt = await router.execute_raw("sms mom that i will be late")
                self.assertEqual(
                    prompt.message,
                    'Send SMS to Fake Mom (555-0100) saying "I will be late"?',
                )
                reply = await router.execute_raw(answer)
                self.assertEqual(reply.message, "Cancelled.")
                self.assertEqual(calls, [["termux-contact-list"]])

        router, calls, _kwargs, _procs = self.make_runner()
        await router.execute_raw("sms mom that i will be late")
        result = await router.execute_raw("y")
        self.assertTrue(result.ok, result.message)
        self.assertEqual(calls[1], ["termux-sms-send", "-n", "+5550100"])
        self.assertFalse(any(argv[0] == "termux-telephony-call" for argv in calls))

    async def test_cancel_clears_pending_confirmation(self) -> None:
        router, calls, _kwargs, _procs = self.make_runner()
        await router.execute_raw("sms mom that i will be late")
        cancelled = await router.execute_raw("no")
        self.assertEqual(cancelled.message, "Cancelled.")
        result = await router.execute_raw("yes")
        self.assertFalse(result.ok)
        self.assertEqual(calls, [["termux-contact-list"]])

    async def test_multiword_contact_name_without_saying(self) -> None:
        router, calls, _kwargs, procs = self.make_runner()
        prompt = await router.execute_raw("sms Fake Mom i will be late")
        self.assertEqual(
            prompt.message,
            'Send SMS to Fake Mom (555-0100) saying "I will be late"?',
        )
        self.assertEqual(calls, [["termux-contact-list"]])
        result = await router.execute_raw("yes")
        self.assertTrue(result.ok, result.message)
        self.assertEqual(result.message, SUCCESS_LINE)
        self.assertEqual(calls[1], ["termux-sms-send", "-n", "+5550100"])
        self.assertEqual(procs[1].stdin_data, b"I will be late")

    async def test_direct_numbers_are_cleaned_and_sent_via_stdin(self) -> None:
        cases = (
            (
                "sms 555-0100 that i will be late",
                "+5550100",
            ),
            (
                "text +1 (555) 010-0100 saying i will be late",
                "+15550100100",
            ),
            (
                "send sms to 555 0101 saying i will be late",
                "+5550101",
            ),
        )
        for phrase, expected_number in cases:
            with self.subTest(phrase=phrase):
                router, calls, _kwargs, procs = self.make_runner()
                prompt = await router.execute_raw(phrase)
                self.assertEqual(
                    prompt.message,
                    f'Send SMS to {expected_number} saying "I will be late"?',
                )
                self.assertEqual(calls, [])
                result = await router.execute_raw("yes")
                self.assertTrue(result.ok, result.message)
                self.assertEqual(
                    result.message,
                    f"SMS to {expected_number} handed to phone. Check Messages.",
                )
                self.assertEqual(
                    calls,
                    [
                        ["termux-sms-send", "-n", expected_number],
                        [
                            "termux-notification",
                            "--content",
                            f"SMS to {expected_number} handed to phone. "
                            'Check Messages.\nI will be late',
                        ],
                    ],
                )
                self.assertEqual(procs[0].stdin_data, b"I will be late")

    async def test_number_with_message_without_connector(self) -> None:
        router, calls, _kwargs, procs = self.make_runner()
        prompt = await router.execute_raw("text 555 0101 i will be late")
        self.assertEqual(
            prompt.message,
            'Send SMS to +5550101 saying "I will be late"?',
        )
        result = await router.execute_raw("yes")
        self.assertTrue(result.ok, result.message)
        self.assertEqual(calls[0], ["termux-sms-send", "-n", "+5550101"])
        self.assertEqual(procs[0].stdin_data, b"I will be late")

    async def test_missing_message_asks_what_to_say_then_confirms(self) -> None:
        router, calls, _kwargs, procs = self.make_runner()
        prompt = await router.execute_raw("sms mom")
        self.assertEqual(prompt.message, "What should I say?")
        self.assertEqual(calls, [])

        cancel = await router.execute_raw("cancel")
        self.assertEqual(cancel.message, "Cancelled.")
        self.assertEqual(calls, [])

        prompt = await router.execute_raw("sms mom")
        self.assertEqual(prompt.message, "What should I say?")
        confirm = await router.execute_raw("that i will be late")
        self.assertEqual(
            confirm.message,
            'Send SMS to Fake Mom (555-0100) saying "I will be late"?',
        )
        self.assertEqual(calls, [["termux-contact-list"]])
        self.assertFalse(any(argv[0] == "termux-sms-send" for argv in calls))

        result = await router.execute_raw("yes")
        self.assertTrue(result.ok, result.message)
        self.assertEqual(calls[1], ["termux-sms-send", "-n", "+5550100"])
        self.assertEqual(procs[1].stdin_data, b"I will be late")

    async def test_message_is_never_parsed_as_command_or_negation(self) -> None:
        router, calls, _kwargs, procs = self.make_runner()
        prompt = await router.execute_raw("sms mom that don't call me")
        self.assertEqual(
            prompt.message,
            'Send SMS to Fake Mom (555-0100) saying "Don\'t call me"?',
        )
        self.assertEqual(calls, [["termux-contact-list"]])
        result = await router.execute_raw("yes")
        self.assertTrue(result.ok, result.message)
        self.assertEqual(result.message, SUCCESS_LINE)
        self.assertEqual(calls[1], ["termux-sms-send", "-n", "+5550100"])
        self.assertEqual(procs[1].stdin_data, b"Don't call me")
        self.assertEqual(
            calls[2],
            [
                "termux-notification",
                "--content",
                SUCCESS_LINE + "\nDon't call me",
            ],
        )

        # The follow-up answer to "What should I say?" is also raw message
        # text, never a negated command.
        router, calls, _kwargs, procs = self.make_runner()
        await router.execute_raw("sms mom")
        confirm = await router.execute_raw("don't call me")
        self.assertEqual(
            confirm.message,
            'Send SMS to Fake Mom (555-0100) saying "Don\'t call me"?',
        )
        result = await router.execute_raw("yes")
        self.assertTrue(result.ok, result.message)
        self.assertEqual(procs[1].stdin_data, b"Don't call me")

    async def test_spacing_case_emoji_and_punctuation_preserved(self) -> None:
        router, calls, _kwargs, procs = self.make_runner()
        prompt = await router.execute_raw(
            "sms mom that i will be   late!! 😊 LoVe YOU"
        )
        self.assertEqual(
            prompt.message,
            'Send SMS to Fake Mom (555-0100) saying '
            '"I will be   late!! 😊 LoVe YOU"?',
        )
        result = await router.execute_raw("yes")
        self.assertTrue(result.ok, result.message)
        self.assertEqual(
            procs[1].stdin_data,
            "I will be   late!! 😊 LoVe YOU".encode("utf-8"),
        )
        self.assertIn(
            "I will be   late!! 😊 LoVe YOU",
            calls[2][2],
        )

    async def test_multiple_matches_pick_then_confirm_then_send(self) -> None:
        contacts = [
            {"name": "Fake Alex Smith", "number": "555-0300"},
            {"name": "Fake Alex Jones", "number": "555-0301"},
            {"name": "Fake Bob", "number": "555-0302"},
        ]
        router, calls, _kwargs, procs = self.make_runner(contacts)
        listing = await router.execute_raw("sms alex saying i will be late")
        self.assertTrue(listing.ok, listing.message)
        self.assertIn("1. Fake Alex Smith: 555-0300", listing.message)
        self.assertIn("2. Fake Alex Jones: 555-0301", listing.message)
        self.assertNotIn("Fake Bob", listing.message)
        self.assertEqual(calls, [["termux-contact-list"]])

        prompt = await router.execute_raw("2")
        self.assertEqual(
            prompt.message,
            'Send SMS to Fake Alex Jones (555-0301) saying "I will be late"?',
        )
        self.assertEqual(calls, [["termux-contact-list"]])
        result = await router.execute_raw("yes")
        self.assertTrue(result.ok, result.message)
        self.assertEqual(
            result.message,
            "SMS to Fake Alex Jones handed to phone. Check Messages.",
        )
        self.assertEqual(calls[1], ["termux-sms-send", "-n", "+5550301"])
        self.assertEqual(procs[1].stdin_data, b"I will be late")

    async def test_multiple_matches_can_be_cancelled(self) -> None:
        contacts = [
            {"name": "Fake Alex Smith", "number": "555-0300"},
            {"name": "Fake Alex Jones", "number": "555-0301"},
        ]
        router, calls, _kwargs, _procs = self.make_runner(contacts)
        await router.execute_raw("sms alex saying i will be late")
        cancelled = await router.execute_raw("no")
        self.assertEqual(cancelled.message, "Cancelled.")
        self.assertEqual(calls, [["termux-contact-list"]])
        result = await router.execute_raw("yes")
        self.assertFalse(result.ok)
        self.assertEqual(calls, [["termux-contact-list"]])

    async def test_no_contact_found_does_not_send(self) -> None:
        router, calls, _kwargs, _procs = self.make_runner()
        response = await router.execute_raw("sms Nobody that i will be late")
        self.assertFalse(response.ok)
        self.assertEqual(response.message, "No contact found for Nobody.")
        self.assertEqual(calls, [["termux-contact-list"]])

    async def test_reject_star_hash_and_commas(self) -> None:
        for phrase in (
            "sms *123# hi",
            "sms 555,0100 hi",
            "text #31 hi",
            "send sms to 555#0100 saying hi",
        ):
            with self.subTest(phrase=phrase):
                with self.assertRaises(ParseError) as cm:
                    parse_command(phrase)
                self.assertEqual(cm.exception.code, "invalid_argument")
                router, calls, _kwargs, _procs = self.make_runner()
                response = await router.execute_raw(phrase)
                self.assertFalse(response.ok)
                self.assertIn("Invalid phone number", response.message)
                self.assertEqual(calls, [])

    async def test_negation_and_questions_do_nothing(self) -> None:
        for phrase in (
            "don't sms mom that i will be late",
            "do not text mom saying hi",
            "never sms mom hi",
            "not send sms to mom saying hi",
            "please don't text mom hi",
            "don't send a message to mom hi",
            "do not send a message to mom",
            "never message mom hi",
            "don't message mom hi",
        ):
            with self.subTest(phrase=phrase):
                with self.assertRaises(ParseError) as cm:
                    parse_command(phrase)
                self.assertEqual(cm.exception.code, "noop")
                router, calls, _kwargs, _procs = self.make_runner()
                response = await router.execute_raw(phrase)
                self.assertFalse(response.ok)
                self.assertEqual(response.message, "Okay, doing nothing.")
                self.assertEqual(calls, [])

        for phrase in (
            "did mom text me?",
            "what did mom text me?",
            "has mom texted?",
            "should i sms mom?",
            "is there a message from mom?",
        ):
            with self.subTest(phrase=phrase):
                with self.assertRaises(ParseError):
                    parse_command(phrase)
                router, calls, _kwargs, _procs = self.make_runner()
                response = await router.execute_raw(phrase)
                self.assertFalse(response.ok)
                self.assertEqual(
                    response.message, "I can't check the message state."
                )
                self.assertEqual(calls, [])

    async def test_never_fuzzy_match_into_sms(self) -> None:
        for phrase in (
            "smz mom hi",
            "tex mom hi",
            "send a messge to mom hi",
        ):
            with self.subTest(phrase=phrase):
                with self.assertRaises(ParseError):
                    parse_command(phrase)
                router, calls, _kwargs, _procs = self.make_runner()
                response = await router.execute_raw(phrase)
                self.assertFalse(response.ok)
                self.assertEqual(calls, [])

    async def test_more_misspelled_words_never_send_or_call(self) -> None:
        for phrase in (
            "snd sms mom hi",
            "smss mom hi",
            "cal mom",
            "massage mom",
            "send a smss to mom hi",
            "send a massage to mom hi",
            "send a txt to mom hi",
            "send a tex to mom hi",
        ):
            with self.subTest(phrase=phrase):
                with self.assertRaises(ParseError):
                    parse_command(phrase)
                router, calls, _kwargs, _procs = self.make_runner()
                response = await router.execute_raw(phrase)
                self.assertFalse(response.ok)
                self.assertEqual(calls, [])

    async def test_message_without_sms_or_text_opens_messenger_menu(self) -> None:
        for phrase in ("message", "send a message"):
            with self.subTest(phrase=phrase):
                with self.assertRaises(ParseError) as cm:
                    parse_command(phrase)
                self.assertEqual(cm.exception.code, "missing_argument")

        cases = (
            ("message mom hi", "mom", "Hi"),
            ("message Fake Mom that i will be late", "Fake Mom", "I will be late"),
            ("messages mom hi", "mom", "Hi"),
            ("send message to mom hi", "mom", "Hi"),
            ("send messages to mom hi", "mom", "Hi"),
            ("send a message to mom hi", "mom", "Hi"),
            (
                "send a message to mom saying i will be late",
                "mom",
                "I will be late",
            ),
            ("send mom a message saying hi", "mom", "Hi"),
            ("send Fake Mom a message saying hi", "Fake Mom", "Hi"),
            ("please send a message to mom hi", "mom", "Hi"),
            ("can you send a message to mom hi", "mom", "Hi"),
        )
        for phrase, expected_target, expected_message in cases:
            with self.subTest(phrase=phrase):
                request = parse_command(phrase)
                self.assertEqual(request.intent, "message.request")
                self.assertEqual(request.args, {"target": expected_target})
                self.assertEqual(request.source["text"], "message")
                debug_json = json.dumps(
                    request.to_dict(), ensure_ascii=False
                )
                self.assertNotIn(expected_message, debug_json)

                router, calls, _kwargs, _procs = self.make_runner()
                response = await router.execute_raw(phrase)
                self.assertTrue(response.ok, response.message)
                self.assertEqual(response.action, "messenger_menu")
                self.assertEqual(calls, [])

                confirm = await router.execute_raw("sms")
                self.assertEqual(
                    confirm.message,
                    'Send SMS to Fake Mom (555-0100) saying '
                    f'"{expected_message}"?',
                )
                self.assertEqual(calls, [["termux-contact-list"]])
                cancelled = await router.execute_raw("no")
                self.assertEqual(cancelled.message, "Cancelled.")
                self.assertEqual(calls, [["termux-contact-list"]])

    def test_other_correctly_spelled_commands_are_unchanged(self) -> None:
        cases = (
            (
                "send README.md",
                "file.share",
                {"path": "README.md"},
            ),
            (
                "please send README.md",
                "file.share",
                {"path": "README.md"},
            ),
            (
                "send a notification saying hi",
                "notification.show",
                {"text": "hi"},
            ),
            (
                "send me a notification saying hi",
                "notification.show",
                {"text": "hi"},
            ),
            (
                "send a notification saying a message",
                "notification.show",
                {"text": "a message"},
            ),
            (
                "send a text message to mom saying i will be late",
                "sms.request",
                {"target": "mom"},
            ),
            (
                "send sms to mom saying i will be late",
                "sms.request",
                {"target": "mom"},
            ),
        )
        for raw, intent, args in cases:
            with self.subTest(raw=raw):
                request = parse_command(raw)
                self.assertEqual(request.intent, intent)
                self.assertEqual(request.args, args)

    async def test_message_questions_still_report_message_state(self) -> None:
        for phrase in (
            "did mom message me?",
            "is there a message from mom?",
            "should i send a message to mom?",
        ):
            with self.subTest(phrase=phrase):
                with self.assertRaises(ParseError):
                    parse_command(phrase)
                router, calls, _kwargs, _procs = self.make_runner()
                response = await router.execute_raw(phrase)
                self.assertFalse(response.ok)
                self.assertEqual(
                    response.message, "I can't check the message state."
                )
                self.assertEqual(calls, [])

    async def test_sms_errors_are_shown_and_do_not_post_success(self) -> None:
        router, calls, _kwargs, _procs = self.make_runner(
            sms_stderr=b"Fake sms permission denied",
            sms_returncode=1,
        )
        await router.execute_raw("sms mom that i will be late")
        result = await router.execute_raw("yes")
        self.assertFalse(result.ok)
        self.assertIn("termux-sms-send", result.message)
        self.assertIn("Fake sms permission denied", result.message)
        self.assertNotIn("handed to phone", result.message)
        self.assertEqual(
            calls,
            [
                ["termux-contact-list"],
                ["termux-sms-send", "-n", "+5550100"],
            ],
        )

    async def test_sms_timeout_kills_proc_and_shows_clear_error(self) -> None:
        router, calls, _kwargs, procs = self.make_runner(sms_timeout=True)
        await router.execute_raw("sms mom that i will be late")
        result = await router.execute_raw("yes")
        self.assertFalse(result.ok)
        self.assertIn("timed out", result.message)
        self.assertIn("termux-sms-send", result.message)
        self.assertNotIn("+5550100", result.message)
        self.assertNotIn("handed to phone", result.message)
        self.assertTrue(procs[1].killed)
        self.assertTrue(procs[1].waited)
        self.assertEqual(
            calls,
            [
                ["termux-contact-list"],
                ["termux-sms-send", "-n", "+5550100"],
            ],
        )

    async def test_platform_send_sms_rejects_bad_number_without_spawning(self) -> None:
        platform = _real_platform()
        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=AssertionError("must not spawn"),
        ):
            with self.assertRaises(PlatformError):
                await platform.send_sms("555,0100", "Hi")

    def test_help_and_readme_document_sms_within_40_columns(self) -> None:
        for line in HELP_TEXT.splitlines():
            self.assertLessEqual(len(line), 40, line)
        self.assertIn("sms <name|number>", HELP_TEXT)
        self.assertIn("Send SMS", HELP_TEXT)
        self.assertIn("(also: text, send sms)", HELP_TEXT)
        readme = (ROOT / "README.md").read_text()
        self.assertIn("SMS", readme)
        self.assertIn("termux-sms-send", readme)


if __name__ == "__main__":
    unittest.main()
