"""Messenger menu, WhatsApp placeholder, and default messenger tests.

Pipeline tests go from typed text through the parser and router to the real
TermuxPlatform, mocking only ``asyncio.create_subprocess_exec``. All contact
names, numbers and messages are made up.
"""

from __future__ import annotations

import asyncio
import functools
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from textual.widgets import Input

from jarvis_foss.core.parser import ParseError, parse_command
from jarvis_foss.core.router import CommandRouter
from jarvis_foss.platforms.termux import TermuxPlatform
from jarvis_foss.tui.app import JarvisApp
from jarvis_foss.tui.screens import HELP_TEXT
from jarvis_foss.tui.settings import (
    load_default_messenger,
    load_settings,
    load_spinner_speed,
    normalize_default_messenger,
    save_default_messenger,
    save_spinner_speed,
    settings_path,
)
from jarvis_foss.tui.widgets import ActivitySpinner, OutputLog
from tests.fake_platform import FakePlatform

FAKE_CONTACTS = [
    {"name": "Fake Mom", "number": "555-0100"},
    {"name": "Fake Dad", "number": "555-0101"},
]
FAKE_CONTACTS_JSON = json.dumps(FAKE_CONTACTS).encode()
WHATSAPP_LINE = "WhatsApp isn't available yet. It needs internet."
SUCCESS_LINE = "SMS to Fake Mom handed to phone. Check Messages."


class _FakeProc:
    def __init__(self, stdout: bytes = b"", stderr: bytes = b"", returncode: int = 0):
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode
        self.stdin_data: bytes | None = None

    async def communicate(self, input: bytes | None = None):
        self.stdin_data = input
        return self.stdout, self.stderr

    async def wait(self):
        return None

    def kill(self):
        return None


def _real_platform() -> TermuxPlatform:
    platform = TermuxPlatform()
    platform._missing_tools = []
    return platform


class TestMessengerPipeline(unittest.IsolatedAsyncioTestCase):
    def make_runner(self, default_messenger: str = "ask"):
        platform = _real_platform()
        router = CommandRouter(platform, default_messenger=default_messenger)
        calls: list[list[str]] = []
        procs: list[_FakeProc] = []

        def fake_exec(*args, **kwargs):
            argv = [str(arg) for arg in args]
            calls.append(argv)
            proc = _FakeProc()
            if argv and argv[0] == "termux-contact-list":
                proc.stdout = FAKE_CONTACTS_JSON
            procs.append(proc)
            return proc

        patcher = patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=fake_exec,
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        return router, calls, procs

    def test_generic_phrases_parse_hide_message_and_keep_old_tell_me(self) -> None:
        cases = (
            ("message mom that i will be late", "mom"),
            ("msg mom i will be late", "mom"),
            ("send a message to mom saying i will be late", "mom"),
            ("tell mom that i will be late", "mom"),
            ("send mom a message saying hi", "mom"),
        )
        for phrase, target in cases:
            with self.subTest(phrase=phrase):
                request = parse_command(phrase)
                self.assertEqual(request.intent, "message.request")
                self.assertEqual(request.args, {"target": target})
                self.assertEqual(request.source["text"], "message")
                debug_json = json.dumps(request.to_dict(), ensure_ascii=False)
                self.assertNotIn("late", debug_json)
                self.assertNotIn("Hi", debug_json)

        old_tell = parse_command("tell me Alice's phone number")
        self.assertEqual(old_tell.intent, "contacts.find")
        self.assertEqual(old_tell.args, {"name": "Alice"})

        explicit = parse_command("sms mom i will be late")
        self.assertEqual(explicit.intent, "sms.request")
        whatsapp = parse_command("whatsapp mom that hi")
        self.assertEqual(whatsapp.intent, "whatsapp.request")
        self.assertEqual(whatsapp.args, {"target": "mom"})

    async def test_ask_default_menu_then_sms_confirms_and_sends_only_yes(self) -> None:
        router, calls, procs = self.make_runner()
        menu = await router.execute_raw("message mom that i will be late")
        self.assertTrue(menu.ok)
        self.assertEqual(menu.action, "messenger_menu")
        self.assertEqual(calls, [])
        self.assertNotIn(
            "I will be late",
            json.dumps(router.last_request.to_dict(), ensure_ascii=False),
        )

        cancelled = await router.execute_raw("cancel")
        self.assertEqual(cancelled.message, "Cancelled.")
        self.assertEqual(calls, [])

        router, calls, procs = self.make_runner()
        await router.execute_raw("message mom that i will be late")
        confirm = await router.execute_raw("sms")
        self.assertEqual(
            confirm.message,
            'Send SMS to Fake Mom (555-0100) saying "I will be late"?',
        )
        self.assertEqual(calls, [["termux-contact-list"]])
        self.assertFalse(any(argv[0] == "termux-sms-send" for argv in calls))

        result = await router.execute_raw("yes")
        self.assertTrue(result.ok, result.message)
        self.assertEqual(result.message, SUCCESS_LINE)
        self.assertEqual(calls[1], ["termux-sms-send", "-n", "+5550100"])
        self.assertEqual(procs[1].stdin_data, b"I will be late")

    async def test_default_sms_skips_menu_but_still_confirms(self) -> None:
        router, calls, procs = self.make_runner(default_messenger="sms")
        prompt = await router.execute_raw("msg mom that i will be late")
        self.assertEqual(
            prompt.message,
            'Send SMS to Fake Mom (555-0100) saying "I will be late"?',
        )
        self.assertNotEqual(prompt.action, "messenger_menu")
        self.assertEqual(calls, [["termux-contact-list"]])
        result = await router.execute_raw("y")
        self.assertTrue(result.ok, result.message)
        self.assertEqual(calls[1], ["termux-sms-send", "-n", "+5550100"])
        self.assertEqual(procs[1].stdin_data, b"I will be late")

    async def test_whatsapp_explicit_and_menu_never_run_any_command(self) -> None:
        router, calls, _procs = self.make_runner()
        response = await router.execute_raw("whatsapp mom that hi")
        self.assertFalse(response.ok)
        self.assertEqual(response.message, WHATSAPP_LINE)
        self.assertEqual(calls, [])

        router, calls, _procs = self.make_runner()
        menu = await router.execute_raw("message mom that hi")
        self.assertEqual(menu.action, "messenger_menu")
        placeholder = await router.execute_raw("whatsapp")
        self.assertFalse(placeholder.ok)
        self.assertEqual(placeholder.message, WHATSAPP_LINE)
        self.assertEqual(calls, [])

        # Even with default SMS, WhatsApp never falls back to SMS.
        router, calls, _procs = self.make_runner(default_messenger="sms")
        response = await router.execute_raw("whatsapp mom that hi")
        self.assertEqual(response.message, WHATSAPP_LINE)
        self.assertEqual(calls, [])

    async def test_negation_questions_and_typos_never_open_menu_or_send(self) -> None:
        for phrase in (
            "don't message mom hi",
            "do not send a message to mom",
            "never msg mom hi",
            "don't tell mom hi",
            "don't whatsapp mom hi",
            "never whatsapp mom hi",
        ):
            with self.subTest(phrase=phrase):
                with self.assertRaises(ParseError) as cm:
                    parse_command(phrase)
                self.assertEqual(cm.exception.code, "noop")
                router, calls, _procs = self.make_runner()
                response = await router.execute_raw(phrase)
                self.assertEqual(response.message, "Okay, doing nothing.")
                self.assertEqual(calls, [])

        for phrase in (
            "did mom message me?",
            "should i send a message to mom?",
            "should i whatsapp mom?",
        ):
            with self.subTest(phrase=phrase):
                with self.assertRaises(ParseError) as cm:
                    parse_command(phrase)
                self.assertEqual(cm.exception.code, "query_sms")
                router, calls, _procs = self.make_runner()
                response = await router.execute_raw(phrase)
                self.assertEqual(
                    response.message, "I can't check the message state."
                )
                self.assertEqual(calls, [])

        for phrase in (
            "mesage mom hi",
            "massage mom hi",
            "whatsap mom hi",
            "send a mesage to mom hi",
        ):
            with self.subTest(phrase=phrase):
                with self.assertRaises(ParseError):
                    parse_command(phrase)
                router, calls, _procs = self.make_runner()
                response = await router.execute_raw(phrase)
                self.assertFalse(response.ok)
                self.assertEqual(calls, [])

    async def test_message_text_is_never_parsed_as_a_command(self) -> None:
        router, calls, procs = self.make_runner()
        menu = await router.execute_raw("message mom that sms dad hi")
        self.assertEqual(menu.action, "messenger_menu")
        confirm = await router.execute_raw("sms")
        self.assertEqual(
            confirm.message,
            'Send SMS to Fake Mom (555-0100) saying "Sms dad hi"?',
        )
        result = await router.execute_raw("yes")
        self.assertTrue(result.ok, result.message)
        self.assertEqual(calls[1], ["termux-sms-send", "-n", "+5550100"])
        self.assertEqual(procs[1].stdin_data, b"Sms dad hi")

    def test_help_fits_40_columns_and_documents_messenger(self) -> None:
        for line in HELP_TEXT.splitlines():
            self.assertLessEqual(len(line), 40, line)
        self.assertIn("message", HELP_TEXT)
        self.assertIn("whatsapp", HELP_TEXT)


class TempConfigMixin:
    def setUpTempConfig(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp_path = Path(self._tmp.name)
        self.config_root = self.tmp_path / "xdg-config"
        self.env_patch = patch.dict(
            os.environ,
            {
                "HOME": str(self.tmp_path),
                "XDG_CONFIG_HOME": str(self.config_root),
            },
        )
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)


class TestDefaultMessengerSetting(TempConfigMixin, unittest.TestCase):
    def setUp(self) -> None:
        self.setUpTempConfig()

    def test_default_and_save_preserves_spinner_speed(self) -> None:
        self.assertEqual(load_default_messenger(), "ask")
        self.assertIsNone(save_spinner_speed(7))
        self.assertIsNone(save_default_messenger("sms"))
        self.assertEqual(load_default_messenger(), "sms")
        self.assertEqual(load_spinner_speed(), 7)
        data = json.loads(settings_path().read_text(encoding="utf-8"))
        self.assertEqual(data["default_messenger"], "sms")
        self.assertEqual(data["spinner_speed"], 7)

        self.assertIsNone(save_spinner_speed(3))
        self.assertEqual(load_default_messenger(), "sms")
        self.assertEqual(load_spinner_speed(), 3)

        # WhatsApp cannot be selected as a default.
        self.assertIsNone(save_default_messenger("whatsapp"))
        self.assertEqual(load_default_messenger(), "ask")
        self.assertEqual(normalize_default_messenger("whatsapp"), "ask")
        self.assertEqual(load_settings()["spinner_speed"], 3)


def output_text(output: OutputLog) -> str:
    # The narrow test screen wraps long lines; collapse whitespace so
    # assertions compare the full message text.
    text = "\n".join(line.text for line in output.lines)
    return " ".join(text.split())


def rendered_text(screen) -> str:
    strips = screen._compositor.render_strips(screen.size)
    return "\n".join(strip.text for strip in strips)


async def type_text(pilot, text: str) -> None:
    keys = ["space" if ch == " " else ch for ch in text]
    if keys:
        await pilot.press(*keys)
        await pilot.pause()


async def wait_until(predicate, timeout: float = 2.0) -> None:
    deadline = asyncio.get_running_loop().time() + timeout
    while not predicate():
        if asyncio.get_running_loop().time() >= deadline:
            raise AssertionError("Timed out waiting for condition")
        await asyncio.sleep(0.005)


async def click_menu_row(app: JarvisApp, pilot, list_id: str, rows, label: str) -> None:
    screen = app.screen
    index = next(i for i, row in enumerate(rows) if row.label == label)
    option_list = screen.query_one(list_id)
    visible_y = index - int(option_list.scroll_y)
    clicked = await pilot.click(list_id, offset=(3, visible_y))
    assert clicked
    await pilot.pause()


async def click_messenger_row(app: JarvisApp, pilot, label: str) -> None:
    screen = app.screen
    await click_menu_row(
        app, pilot, "#messenger-menu-list", screen._messenger.rows, label
    )


def run_async(fn):
    @functools.wraps(fn)
    def wrapper(self):
        asyncio.run(fn(self))

    return wrapper


class TestMessengerMenuHeadless(TempConfigMixin, unittest.TestCase):
    def setUp(self) -> None:
        self.setUpTempConfig()
        self.platform = FakePlatform()
        self.platform.contacts = [
            {"name": "Fake Alice", "number": "555-0100"},
            {"name": "Fake Bob", "number": "555-0101"},
        ]
        self.app = JarvisApp(platform=self.platform)
        self.cycle_patch = patch(
            "jarvis_foss.tui.widgets.spinner_cycle_frames_for_level",
            return_value=6,
        )
        self.cycle_patch.start()
        self.addCleanup(self.cycle_patch.stop)
        self.seconds_patch = patch(
            "jarvis_foss.tui.widgets.spinner_cycle_seconds",
            return_value=0.03,
        )
        self.seconds_patch.start()
        self.addCleanup(self.seconds_patch.stop)
        self.interval_patch = patch.object(
            ActivitySpinner, "STEP_INTERVAL", 0.005
        )
        self.interval_patch.start()
        self.addCleanup(self.interval_patch.stop)

    @run_async
    async def test_menu_arrows_enter_whatsapp_shows_placeholder(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await type_text(pilot, "message Fake Alice that hi")
            await pilot.press("enter")
            screen = self.app.screen
            await wait_until(
                lambda: screen.query_one("#messenger-menu").display
            )
            labels = [row.label for row in screen._messenger.rows]
            self.assertEqual(labels, ["SMS", "WhatsApp (coming soon)"])
            self.assertTrue(
                screen.query_one("#command-input", Input).has_focus
            )
            text = rendered_text(screen)
            self.assertIn("SMS", text)
            self.assertIn("WhatsApp (coming soon)", text)
            self.assertNotIn("Say sms to send a text", text)

            await pilot.press("down")
            await pilot.pause()
            self.assertEqual(
                screen._messenger.highlighted_row.label,
                "WhatsApp (coming soon)",
            )
            await pilot.press("enter")
            await wait_until(
                lambda: WHATSAPP_LINE
                in output_text(screen.query_one("#output", OutputLog))
            )
            self.assertFalse(screen.query_one("#messenger-menu").display)
            self.assertEqual(self.platform.send_sms_calls, [])
            self.assertEqual(self.platform.contacts_calls, 0)

    @run_async
    async def test_typing_sms_selects_and_confirms_then_yes_sends(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await type_text(pilot, "message Fake Alice that hi")
            await pilot.press("enter")
            screen = self.app.screen
            await wait_until(
                lambda: screen.query_one("#messenger-menu").display
            )
            await type_text(pilot, "sms")
            await pilot.press("enter")
            await wait_until(
                lambda: "Send SMS to Fake Alice (555-0100)"
                in output_text(screen.query_one("#output", OutputLog))
            )
            self.assertFalse(screen.query_one("#messenger-menu").display)
            self.assertEqual(self.platform.send_sms_calls, [])
            await type_text(pilot, "yes")
            await pilot.press("enter")
            await wait_until(
                lambda: self.platform.send_sms_calls
                == [("555-0100", "Hi")]
            )
            self.assertIn(
                "SMS to Fake Alice handed to phone. Check Messages.",
                output_text(screen.query_one("#output", OutputLog)),
            )

    @run_async
    async def test_typing_whatsapp_and_touch_selection(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await type_text(pilot, "msg Fake Alice that hi")
            await pilot.press("enter")
            screen = self.app.screen
            await wait_until(
                lambda: screen.query_one("#messenger-menu").display
            )
            await type_text(pilot, "whatsapp")
            await pilot.press("enter")
            await wait_until(
                lambda: WHATSAPP_LINE
                in output_text(screen.query_one("#output", OutputLog))
            )
            self.assertEqual(self.platform.send_sms_calls, [])

        app2 = JarvisApp(platform=self.platform)
        async with app2.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await type_text(pilot, "tell Fake Alice that hi")
            await pilot.press("enter")
            screen = app2.screen
            await wait_until(
                lambda: screen.query_one("#messenger-menu").display
            )
            await click_messenger_row(
                app2, pilot, "WhatsApp (coming soon)"
            )
            await wait_until(
                lambda: WHATSAPP_LINE
                in output_text(screen.query_one("#output", OutputLog))
            )
            self.assertEqual(self.platform.send_sms_calls, [])

    @run_async
    async def test_escape_and_cancel_stop_the_menu(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await type_text(pilot, "message Fake Alice that hi")
            await pilot.press("enter")
            screen = self.app.screen
            await wait_until(
                lambda: screen.query_one("#messenger-menu").display
            )
            await pilot.press("escape")
            await pilot.pause()
            self.assertFalse(screen.query_one("#messenger-menu").display)
            self.assertIn(
                "Cancelled.",
                output_text(screen.query_one("#output", OutputLog)),
            )
            self.assertEqual(self.platform.send_sms_calls, [])
            self.assertEqual(self.platform.contacts_calls, 0)

            await type_text(pilot, "message Fake Alice that hi")
            await pilot.press("enter")
            await wait_until(
                lambda: screen.query_one("#messenger-menu").display
            )
            await type_text(pilot, "cancel")
            await pilot.press("enter")
            await wait_until(
                lambda: not screen.query_one("#messenger-menu").display
            )
            self.assertEqual(self.platform.send_sms_calls, [])
            self.assertEqual(self.platform.contacts_calls, 0)

    @run_async
    async def test_customize_default_messenger_saved_and_skips_menu(self) -> None:
        save_spinner_speed(7)
        app = JarvisApp(platform=self.platform)
        with patch(
            "jarvis_foss.tui.widgets.spinner_cycle_frames_for_level",
            return_value=6,
        ), patch(
            "jarvis_foss.tui.widgets.spinner_cycle_seconds",
            return_value=0.03,
        ), patch.object(ActivitySpinner, "STEP_INTERVAL", 0.005):
            async with app.run_test(size=(40, 20)) as pilot:
                await pilot.pause()
                screen = app.screen
                await type_text(pilot, "/customize")
                await pilot.press("enter")
                await pilot.pause()
                self.assertIn("Default messenger", rendered_text(screen))
                await click_menu_row(
                    app,
                    pilot,
                    "#slash-menu-list",
                    screen._slash.rows,
                    "Default messenger",
                )
                self.assertEqual(screen._slash.node, "messenger")
                text = rendered_text(screen)
                self.assertIn("Ask every time", text)
                self.assertIn("SMS", text)
                self.assertIn("WhatsApp (coming soon)", text)
                self.assertIn("(current)", text)
                rows = screen._slash.rows
                whatsapp_row = next(
                    row for row in rows if row.label == "WhatsApp (coming soon)"
                )
                self.assertFalse(whatsapp_row.selectable)
                await click_menu_row(
                    app, pilot, "#slash-menu-list", screen._slash.rows, "SMS"
                )
                self.assertEqual(load_default_messenger(), "sms")
                self.assertEqual(load_spinner_speed(), 7)
                data = json.loads(
                    settings_path().read_text(encoding="utf-8")
                )
                self.assertEqual(data["default_messenger"], "sms")
                self.assertEqual(data["spinner_speed"], 7)

                await pilot.press("escape", "escape", "escape")
                await pilot.pause()
                await type_text(pilot, "message Fake Alice that hi")
                await pilot.press("enter")
                await wait_until(
                    lambda: "Send SMS to Fake Alice (555-0100)"
                    in output_text(screen.query_one("#output", OutputLog))
                )
                self.assertFalse(
                    screen.query_one("#messenger-menu").display
                )
                self.assertEqual(
                    self.platform.contacts_calls,
                    1,
                )


if __name__ == "__main__":
    unittest.main()
