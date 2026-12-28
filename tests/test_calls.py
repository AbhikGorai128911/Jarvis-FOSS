"""Phone call command tests from typed text to the real TermuxPlatform.

Only ``asyncio.create_subprocess_exec`` is mocked. All contact names and
numbers in this file are made up. Contact data must never be logged, saved,
or placed in ``/debug`` request output.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from unittest.mock import patch

from jarvis_foss.core.parser import ParseError, parse_command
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


class _FakeProc:
    def __init__(
        self,
        stdout: bytes = b"",
        stderr: bytes = b"",
        returncode: int = 0,
    ) -> None:
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode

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


class TestCalls(unittest.IsolatedAsyncioTestCase):
    def make_runner(
        self,
        contacts: list[dict[str, str]] | None = None,
        *,
        dial_stdout: bytes = b"",
        dial_stderr: bytes = b"",
        dial_returncode: int = 0,
    ):
        platform = _real_platform()
        router = CommandRouter(platform)
        contacts_json = (
            FAKE_CONTACTS_JSON
            if contacts is None
            else json.dumps(contacts).encode()
        )
        calls: list[list[str]] = []

        def fake_exec(*args, **kwargs):
            argv = [str(arg) for arg in args]
            calls.append(argv)
            if argv and argv[0] == "termux-contact-list":
                return _FakeProc(stdout=contacts_json)
            if argv and argv[0] == "termux-telephony-call":
                return _FakeProc(
                    stdout=dial_stdout,
                    stderr=dial_stderr,
                    returncode=dial_returncode,
                )
            return _FakeProc()

        patcher = patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=fake_exec,
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        return router, calls

    def test_parse_call_aliases_and_targets(self) -> None:
        cases = (
            ("call Mom", "Mom"),
            ("phone Mom", "Mom"),
            ("ring Mom", "Mom"),
            ("CALL mom", "mom"),
            ("call 555-0100", "555-0100"),
            ("call +1 (555) 010-0100", "+1 (555) 010-0100"),
            ("please call Fake Mom", "Fake Mom"),
        )
        for phrase, expected_target in cases:
            with self.subTest(phrase=phrase):
                request = parse_command(phrase)
                self.assertEqual(request.intent, "call.request")
                self.assertEqual(
                    request.args, {"target": expected_target}
                )

    async def test_call_contact_asks_first_then_yes_dials(self) -> None:
        router, calls = self.make_runner()
        prompt = await router.execute_raw("call mom")
        self.assertTrue(prompt.ok, prompt.message)
        self.assertEqual(prompt.message, "Call Fake Mom (555-0100)?")
        self.assertEqual(calls, [["termux-contact-list"]])

        # Nothing dials until an explicit yes.
        self.assertNotIn(
            ["termux-telephony-call", "+5550100"], calls
        )

        # The resolved contact details are never put in the request envelope.
        request = router.last_request
        self.assertIsNotNone(request)
        debug_json = json.dumps(request.to_dict(), ensure_ascii=False)
        self.assertNotIn("Fake Mom", debug_json)
        self.assertNotIn("555-0100", debug_json)

        result = await router.execute_raw("yes")
        self.assertTrue(result.ok, result.message)
        self.assertEqual(result.message, "Calling Fake Mom...")
        self.assertEqual(
            calls,
            [
                ["termux-contact-list"],
                ["termux-telephony-call", "+5550100"],
            ],
        )

    async def test_phone_and_ring_aliases_prompt_then_y_dials(self) -> None:
        for phrase in ("phone mom", "ring mom"):
            with self.subTest(phrase=phrase):
                router, calls = self.make_runner()
                prompt = await router.execute_raw(phrase)
                self.assertEqual(prompt.message, "Call Fake Mom (555-0100)?")
                self.assertEqual(calls, [["termux-contact-list"]])
                result = await router.execute_raw("y")
                self.assertTrue(result.ok, result.message)
                self.assertEqual(result.message, "Calling Fake Mom...")
                self.assertEqual(
                    calls,
                    [
                        ["termux-contact-list"],
                        ["termux-telephony-call", "+5550100"],
                    ],
                )

    async def test_only_yes_or_y_dials_anything_else_cancels(self) -> None:
        answers = (
            "no",
            "nope",
            "yeah",
            "yes please",
            "yep",
            "call mom",
            "1",
            "",
            "not yes",
        )
        for answer in answers:
            with self.subTest(answer=answer):
                router, calls = self.make_runner()
                prompt = await router.execute_raw("call mom")
                self.assertEqual(prompt.message, "Call Fake Mom (555-0100)?")
                reply = await router.execute_raw(answer)
                self.assertEqual(reply.message, "Cancelled.")
                self.assertEqual(calls, [["termux-contact-list"]])

    async def test_cancel_clears_pending_confirmation(self) -> None:
        router, calls = self.make_runner()
        await router.execute_raw("call mom")
        cancelled = await router.execute_raw("no")
        self.assertEqual(cancelled.message, "Cancelled.")

        # A bare "yes" after cancellation must not dial.
        result = await router.execute_raw("yes")
        self.assertFalse(result.ok)
        self.assertEqual(calls, [["termux-contact-list"]])

    async def test_direct_number_is_cleaned_and_asked_first(self) -> None:
        cases = (
            ("call 555-0100", "+5550100"),
            ("call +1 (555) 010-0100", "+15550100100"),
            ("phone 555 0101", "+5550101"),
            ("ring +44 20 7946 0958", "+442079460958"),
        )
        for phrase, expected_number in cases:
            with self.subTest(phrase=phrase):
                router, calls = self.make_runner()
                prompt = await router.execute_raw(phrase)
                self.assertEqual(prompt.message, f"Call {expected_number}?")
                self.assertEqual(calls, [])
                result = await router.execute_raw("yes")
                self.assertTrue(result.ok, result.message)
                self.assertEqual(result.message, f"Calling {expected_number}...")
                self.assertEqual(
                    calls,
                    [["termux-telephony-call", expected_number]],
                )

    async def test_reject_star_hash_and_commas(self) -> None:
        for phrase in (
            "call *123#",
            "call 555,0100",
            "call #31",
            "phone 555#0100",
            "ring 555,1234",
        ):
            with self.subTest(phrase=phrase):
                with self.assertRaises(ParseError) as cm:
                    parse_command(phrase)
                self.assertEqual(cm.exception.code, "invalid_argument")
                router, calls = self.make_runner()
                response = await router.execute_raw(phrase)
                self.assertFalse(response.ok)
                self.assertIn("Invalid phone number", response.message)
                self.assertEqual(calls, [])

    async def test_exact_contact_name_wins_over_partial_matches(self) -> None:
        contacts = [
            {"name": "Fake Mommy", "number": "555-0200"},
            {"name": "Fake Mom", "number": "555-0201"},
        ]
        router, calls = self.make_runner(contacts)
        prompt = await router.execute_raw("call fake mom")
        self.assertEqual(prompt.message, "Call Fake Mom (555-0201)?")
        self.assertEqual(calls, [["termux-contact-list"]])

    async def test_single_partial_contact_match(self) -> None:
        router, calls = self.make_runner()
        prompt = await router.execute_raw("call mom")
        self.assertEqual(prompt.message, "Call Fake Mom (555-0100)?")
        self.assertEqual(calls, [["termux-contact-list"]])

    async def test_multiple_matches_are_listed_and_user_picks(self) -> None:
        contacts = [
            {"name": "Fake Alex Smith", "number": "555-0300"},
            {"name": "Fake Alex Jones", "number": "555-0301"},
            {"name": "Fake Bob", "number": "555-0302"},
        ]
        router, calls = self.make_runner(contacts)
        listing = await router.execute_raw("call alex")
        self.assertTrue(listing.ok, listing.message)
        self.assertIn("1. Fake Alex Smith: 555-0300", listing.message)
        self.assertIn("2. Fake Alex Jones: 555-0301", listing.message)
        self.assertNotIn("Fake Bob", listing.message)
        self.assertEqual(calls, [["termux-contact-list"]])

        prompt = await router.execute_raw("2")
        self.assertEqual(
            prompt.message, "Call Fake Alex Jones (555-0301)?"
        )
        self.assertEqual(calls, [["termux-contact-list"]])

        result = await router.execute_raw("yes")
        self.assertTrue(result.ok, result.message)
        self.assertEqual(result.message, "Calling Fake Alex Jones...")
        self.assertEqual(
            calls,
            [
                ["termux-contact-list"],
                ["termux-telephony-call", "+5550301"],
            ],
        )

    async def test_multiple_numbers_for_same_name_are_listed(self) -> None:
        contacts = [
            {"name": "Fake Sam", "number": "555-0400"},
            {"name": "Fake Sam", "number": "555-0401"},
        ]
        router, calls = self.make_runner(contacts)
        listing = await router.execute_raw("call fake sam")
        self.assertIn("1. Fake Sam: 555-0400", listing.message)
        self.assertIn("2. Fake Sam: 555-0401", listing.message)
        self.assertEqual(calls, [["termux-contact-list"]])

        prompt = await router.execute_raw("555-0401")
        self.assertEqual(prompt.message, "Call Fake Sam (555-0401)?")
        self.assertEqual(calls, [["termux-contact-list"]])
        result = await router.execute_raw("y")
        self.assertTrue(result.ok, result.message)
        self.assertEqual(
            calls,
            [
                ["termux-contact-list"],
                ["termux-telephony-call", "+5550401"],
            ],
        )

    async def test_multiple_matches_can_be_cancelled(self) -> None:
        contacts = [
            {"name": "Fake Alex Smith", "number": "555-0300"},
            {"name": "Fake Alex Jones", "number": "555-0301"},
        ]
        router, calls = self.make_runner(contacts)
        await router.execute_raw("call alex")
        cancelled = await router.execute_raw("no")
        self.assertEqual(cancelled.message, "Cancelled.")
        self.assertEqual(calls, [["termux-contact-list"]])

        # The old choice list is gone; "1" is not a call confirmation.
        result = await router.execute_raw("yes")
        self.assertFalse(result.ok)
        self.assertEqual(calls, [["termux-contact-list"]])

    async def test_no_contact_found_says_so_and_does_not_dial(self) -> None:
        router, calls = self.make_runner()
        response = await router.execute_raw("call Nobody")
        self.assertFalse(response.ok)
        self.assertEqual(response.message, "No contact found for Nobody.")
        self.assertEqual(calls, [["termux-contact-list"]])

    async def test_negation_and_questions_do_nothing(self) -> None:
        for phrase in (
            "don't call mom",
            "do not phone mom",
            "never ring mom",
        ):
            with self.subTest(phrase=phrase):
                with self.assertRaises(ParseError) as cm:
                    parse_command(phrase)
                self.assertEqual(cm.exception.code, "noop")
                router, calls = self.make_runner()
                response = await router.execute_raw(phrase)
                self.assertFalse(response.ok)
                self.assertEqual(response.message, "Okay, doing nothing.")
                self.assertEqual(calls, [])

        for phrase in ("did mom call?", "did my phone ring?"):
            with self.subTest(phrase=phrase):
                with self.assertRaises(ParseError):
                    parse_command(phrase)
                router, calls = self.make_runner()
                response = await router.execute_raw(phrase)
                self.assertFalse(response.ok)
                self.assertEqual(
                    response.message, "I can't check the call state."
                )
                self.assertEqual(calls, [])

    async def test_never_fuzzy_match_into_a_call(self) -> None:
        for phrase in ("phne mom", "calll mom"):
            with self.subTest(phrase=phrase):
                with self.assertRaises(ParseError):
                    parse_command(phrase)
                router, calls = self.make_runner()
                response = await router.execute_raw(phrase)
                self.assertFalse(response.ok)
                self.assertEqual(calls, [])

    async def test_dial_errors_are_shown(self) -> None:
        router, calls = self.make_runner(
            dial_stderr=b"Fake dial permission denied",
            dial_returncode=1,
        )
        await router.execute_raw("call mom")
        result = await router.execute_raw("yes")
        self.assertFalse(result.ok)
        self.assertIn("termux-telephony-call", result.message)
        self.assertIn("Fake dial permission denied", result.message)
        self.assertEqual(
            calls,
            [
                ["termux-contact-list"],
                ["termux-telephony-call", "+5550100"],
            ],
        )

    async def test_platform_call_number_rejects_bad_number(self) -> None:
        platform = _real_platform()
        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=AssertionError("must not spawn"),
        ):
            with self.assertRaises(PlatformError):
                await platform.call_number("555,0100")

    def test_help_documents_calls_within_40_columns(self) -> None:
        for line in HELP_TEXT.splitlines():
            self.assertLessEqual(len(line), 40, line)
        self.assertIn("call <name|number>  Phone call", HELP_TEXT)
        self.assertIn("(also: phone, ring)", HELP_TEXT)
        readme = (ROOT / "README.md").read_text()
        self.assertIn("call", readme.lower())


if __name__ == "__main__":
    unittest.main()
