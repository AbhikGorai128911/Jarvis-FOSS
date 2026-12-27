"""Contacts command tests from typed text to the real TermuxPlatform.

Only ``asyncio.create_subprocess_exec`` is mocked. All contact names and
numbers in this file are fake, and contacts data must never be logged, saved,
or placed in ``/debug`` request output.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from unittest.mock import patch

from jarvis_foss.core.parser import parse_command
from jarvis_foss.core.router import CommandRouter
from jarvis_foss.platforms.termux import TermuxPlatform
from jarvis_foss.tui.screens import HELP_TEXT

ROOT = Path(__file__).parent.parent

FAKE_CONTACTS = [
    {"name": "Fake Alice", "number": "555-0100"},
    {"name": "Fake Bob", "number": "555-0101"},
    {"name": "Fake Carol", "number": "555-0102"},
]
FAKE_CONTACTS_JSON = json.dumps(FAKE_CONTACTS).encode()

LIST_PHRASES = (
    "contacts",
    "show my contacts",
    "list my contacts",
    "show me my contacts",
    "what contacts do I have",
    "who is in my contacts",
    "what's in my contacts",
    "view my contacts",
    "give me my contacts",
    "read my contacts",
    "show all my contacts",
    "show phone contacts",
    "check my contact list",
    "which contacts do I have",
)

FIND_PHRASES = (
    ("contacts Alice", "Alice"),
    ("find Alice in my contacts", "Alice"),
    ("search my contacts for Alice", "Alice"),
    ("look up Alice in my contacts", "Alice"),
    ("lookup Alice in my contacts", "Alice"),
    ("what is Alice's number", "Alice"),
    ("what's Alice's phone number", "Alice"),
    ("Alice's phone number", "Alice"),
    ("Alice's number", "Alice"),
    ("Alice's mobile number", "Alice"),
    ("what is the number for Alice", "Alice"),
    ("phone number of Alice", "Alice"),
    ("what is Alice's contact number", "Alice"),
    ("do you know Alice's number", "Alice"),
    ("tell me Alice's phone number", "Alice"),
    ("what is the phone number for Alice", "Alice"),
    ("can you find Alice in my contacts", "Alice"),
    ("get Alice's number", "Alice"),
)


class _FakeProc:
    def __init__(
        self,
        stdout: bytes = b"[]",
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


class TestContacts(unittest.IsolatedAsyncioTestCase):
    async def run_command(
        self,
        raw: str,
        stdout: bytes = FAKE_CONTACTS_JSON,
        *,
        router: CommandRouter | None = None,
    ):
        platform = _real_platform()
        router = router or CommandRouter(platform)
        calls: list[list[str]] = []

        def fake_exec(*args, **kwargs):
            calls.append([str(arg) for arg in args])
            return _FakeProc(stdout=stdout)

        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=fake_exec,
        ):
            response = await router.execute_raw(raw)
        return response, calls, router

    async def test_at_least_ten_phrasings_per_new_intent(self) -> None:
        self.assertGreaterEqual(len(LIST_PHRASES), 10)
        self.assertGreaterEqual(len(FIND_PHRASES), 10)

    async def test_contacts_list_phrases_argv_names_and_count(self) -> None:
        for phrase in LIST_PHRASES:
            with self.subTest(phrase=phrase):
                request = parse_command(phrase)
                self.assertEqual(request.intent, "contacts.list")
                self.assertEqual(request.args, {})

                response, calls, _ = await self.run_command(phrase)
                self.assertTrue(response.ok, response.message)
                self.assertEqual(response.intent, "contacts.list")
                self.assertEqual(calls, [["termux-contact-list"]])
                self.assertEqual(
                    response.message,
                    "Contacts (3):\nFake Alice\nFake Bob\nFake Carol",
                )
                # The list view shows names only, never numbers.
                for contact in FAKE_CONTACTS:
                    self.assertIn(contact["name"], response.message)
                    self.assertNotIn(contact["number"], response.message)

    async def test_contacts_find_phrases_argv_name_and_number(self) -> None:
        for phrase, expected_name in FIND_PHRASES:
            with self.subTest(phrase=phrase):
                request = parse_command(phrase)
                self.assertEqual(request.intent, "contacts.find")
                self.assertEqual(request.args, {"name": expected_name})

                response, calls, _ = await self.run_command(phrase)
                self.assertTrue(response.ok, response.message)
                self.assertEqual(response.intent, "contacts.find")
                self.assertEqual(calls, [["termux-contact-list"]])
                self.assertEqual(
                    response.message, "Fake Alice: 555-0100"
                )

    async def test_contacts_find_preserves_typed_name_case(self) -> None:
        payload = json.dumps(
            [
                {"name": "Fake Mary Jane Watson", "number": "555-0199"},
                {"name": "Fake Bob", "number": "555-0101"},
            ]
        ).encode()
        cases = (
            ("contacts mArY jAnE wAtSoN", "mArY jAnE wAtSoN"),
            (
                "find Mary Jane Watson in my contacts",
                "Mary Jane Watson",
            ),
            (
                "what is Mary Jane Watson's phone number",
                "Mary Jane Watson",
            ),
            ("what is O'Connor's number", "O'Connor"),
        )
        for phrase, expected_name in cases:
            with self.subTest(phrase=phrase):
                request = parse_command(phrase)
                self.assertEqual(request.intent, "contacts.find")
                self.assertEqual(request.args, {"name": expected_name})
                response, calls, _ = await self.run_command(phrase, payload)
                self.assertTrue(response.ok, response.message)
                self.assertEqual(calls, [["termux-contact-list"]])
                if "O'Connor" not in expected_name:
                    self.assertEqual(
                        response.message,
                        "Fake Mary Jane Watson: 555-0199",
                    )

    async def test_contacts_find_case_insensitive_substring_and_max_ten(self) -> None:
        many = [
            {"name": f"Fake Target {index:02d}", "number": f"555-02{index:02d}"}
            for index in range(1, 13)
        ]
        many.insert(0, {"name": "Fake Bob", "number": "555-0101"})
        payload = json.dumps(many).encode()

        response, calls, _ = await self.run_command(
            "contacts target", payload
        )
        self.assertTrue(response.ok, response.message)
        self.assertEqual(calls, [["termux-contact-list"]])
        matches = response.data["contacts"]
        self.assertEqual(len(matches), 10)
        self.assertEqual(matches[0]["name"], "Fake Target 01")
        self.assertEqual(matches[-1]["name"], "Fake Target 10")
        self.assertIn("Fake Target 01: 555-0201", response.message)
        self.assertIn("Fake Target 10: 555-0210", response.message)
        self.assertNotIn("Fake Target 11", response.message)
        self.assertNotIn("Fake Target 12", response.message)
        self.assertNotIn("Fake Bob", response.message)

        # Case-insensitive substring match, not just a prefix or exact name.
        mixed = json.dumps(
            [
                {"name": "Fake ALICE", "number": "555-0300"},
                {"name": "Fake Malice", "number": "555-0301"},
                {"name": "Fake Bob", "number": "555-0302"},
            ]
        ).encode()
        response, calls, _ = await self.run_command(
            "find alice in my contacts", mixed
        )
        self.assertTrue(response.ok, response.message)
        self.assertEqual(calls, [["termux-contact-list"]])
        self.assertEqual(
            response.message,
            "Fake ALICE: 555-0300\nFake Malice: 555-0301",
        )

    async def test_contacts_empty_list(self) -> None:
        for phrase in ("contacts", "show my contacts", "find Alice in my contacts"):
            with self.subTest(phrase=phrase):
                response, calls, _ = await self.run_command(phrase, b"[]")
                self.assertTrue(response.ok, response.message)
                self.assertEqual(response.message, "No contacts found.")
                self.assertEqual(calls, [["termux-contact-list"]])

    async def test_contacts_error_object_does_not_succeed(self) -> None:
        for phrase in ("contacts", "find Alice in my contacts"):
            with self.subTest(phrase=phrase):
                response, calls, _ = await self.run_command(
                    phrase, b'{"error": "Fake permission denied"}'
                )
                self.assertFalse(response.ok)
                self.assertEqual(calls, [["termux-contact-list"]])
                self.assertIsNotNone(response.error)
                self.assertEqual(
                    response.error["code"], "permission_missing"
                )
                self.assertNotIn("Fake Alice", response.message)

    async def test_contacts_typo_asks_did_you_mean_first(self) -> None:
        platform = _real_platform()
        router = CommandRouter(platform)
        calls: list[list[str]] = []

        def fake_exec(*args, **kwargs):
            calls.append([str(arg) for arg in args])
            return _FakeProc(stdout=FAKE_CONTACTS_JSON)

        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=fake_exec,
        ):
            prompt = await router.execute_raw("show my contcts")
            self.assertEqual(prompt.message, "Did you mean: show my contacts?")
            self.assertEqual(calls, [])
            confirmed = await router.execute_raw("yes")
            self.assertTrue(confirmed.ok, confirmed.message)
            self.assertEqual(confirmed.intent, "contacts.list")
            self.assertEqual(calls, [["termux-contact-list"]])

            calls.clear()
            find_prompt = await router.execute_raw(
                "find Alice in my contcts"
            )
            self.assertEqual(
                find_prompt.message,
                "Did you mean: find Alice in my contacts?",
            )
            self.assertEqual(calls, [])
            find_confirmed = await router.execute_raw("yes")
            self.assertTrue(find_confirmed.ok, find_confirmed.message)
            self.assertEqual(find_confirmed.intent, "contacts.find")
            self.assertEqual(calls, [["termux-contact-list"]])

    async def test_contacts_are_not_in_debug_request_envelope(self) -> None:
        response, calls, router = await self.run_command("show my contacts")
        self.assertTrue(response.ok, response.message)
        self.assertEqual(calls, [["termux-contact-list"]])
        request = router.last_request
        self.assertIsNotNone(request)
        debug_json = json.dumps(request.to_dict(), ensure_ascii=False)
        for contact in FAKE_CONTACTS:
            self.assertNotIn(contact["name"], debug_json)
            self.assertNotIn(contact["number"], debug_json)

        response, calls, router = await self.run_command(
            "contacts Alice"
        )
        self.assertTrue(response.ok, response.message)
        request = router.last_request
        self.assertIsNotNone(request)
        debug_json = json.dumps(request.to_dict(), ensure_ascii=False)
        self.assertNotIn("555-0100", debug_json)
        self.assertNotIn("Fake Alice", debug_json)
        self.assertNotIn("Fake Bob", debug_json)

    def test_help_and_readme_document_contacts_and_negation(self) -> None:
        for line in HELP_TEXT.splitlines():
            self.assertLessEqual(len(line), 40, line)
        self.assertIn("contacts", HELP_TEXT)
        self.assertIn("contacts <name>", HELP_TEXT)
        readme = (ROOT / "README.md").read_text()
        self.assertIn("contacts <name>", readme)
        self.assertIn("not turn off wifi", readme)


if __name__ == "__main__":
    unittest.main()
