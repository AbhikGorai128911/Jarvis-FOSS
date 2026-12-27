"""Tests for wake, wifi on/off, fingerprint, scan and pick command groups.

These tests exercise typed text through the real parser, router and
TermuxPlatform. Only subprocess execution, filesystem paths and
``asyncio.sleep`` are mocked.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jarvis_foss.core.parser import ParseError, parse_command
from jarvis_foss.core.router import CommandRouter
from jarvis_foss.platforms.base import PlatformError
from jarvis_foss.platforms.termux import TermuxPlatform
from jarvis_foss.tui.screens import HELP_TEXT

DATA_DIR = Path(__file__).parent / "data"
NEW_INTENTS = (
    "wake.set",
    "wifi.set",
    "fingerprint.auth",
    "file.scan",
    "file.pick",
)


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
        self._timeout = timeout
        self.killed = False
        self.waited = False

    async def communicate(self):
        if self._timeout:
            raise asyncio.TimeoutError()
        return self.stdout, self.stderr

    async def wait(self):
        self.waited = True

    def kill(self):
        self.killed = True


class _SleepDriver:
    """Instant ``asyncio.sleep`` replacement that can mutate files."""

    def __init__(self, on_sleep=None) -> None:
        self.calls = 0
        self.on_sleep = on_sleep

    async def __call__(self, delay: float) -> None:
        self.calls += 1
        if self.on_sleep is not None:
            self.on_sleep(self.calls, delay)


def _real_platform() -> TermuxPlatform:
    platform = TermuxPlatform()
    platform._missing_tools = []
    return platform


class TestNewCommandPhrasesAndParsing(unittest.IsolatedAsyncioTestCase):
    def test_dataset_has_at_least_ten_smart_phrases_per_new_intent(self) -> None:
        phrases = json.loads((DATA_DIR / "phrases.json").read_text())
        counts: dict[str, int] = {}
        for entry in phrases:
            if entry["intent"] not in NEW_INTENTS:
                continue
            counts[entry["intent"]] = counts.get(entry["intent"], 0) + 1
            request = parse_command(entry["text"])
            self.assertEqual(request.intent, entry["intent"], entry["text"])
            self.assertEqual(request.source["match"], "smart", entry["text"])
        for intent in NEW_INTENTS:
            self.assertGreaterEqual(counts.get(intent, 0), 10, intent)

    def test_exact_commands_and_usage_errors(self) -> None:
        cases = (
            ("wake on", "wake.set", {"enabled": True}),
            ("wake off", "wake.set", {"enabled": False}),
            ("wifi on", "wifi.set", {"enabled": True}),
            ("wifi off", "wifi.set", {"enabled": False}),
            ("fingerprint", "fingerprint.auth", {}),
            ("scan README.md", "file.scan", {"path": "README.md"}),
            ("pick", "file.pick", {"name": None}),
            ("pick report.pdf", "file.pick", {"name": "report.pdf"}),
            ('pick "my report.pdf"', "file.pick", {"name": "my report.pdf"}),
        )
        for text, intent, args in cases:
            with self.subTest(text=text):
                request = parse_command(text)
                self.assertEqual(request.intent, intent)
                self.assertEqual(request.args, args)
                self.assertEqual(request.source["match"], "exact")

        # Existing exact wifi behaviour stays unchanged.
        self.assertEqual(parse_command("wifi").intent, "wifi.get")
        self.assertEqual(parse_command("wifi scan").intent, "wifi.scan")

        # Natural scan/fingerprint phrasing must not be treated as a file.
        self.assertEqual(
            parse_command("scan my fingerprint").intent,
            "fingerprint.auth",
        )
        self.assertEqual(parse_command("scan wifi").intent, "wifi.scan")

        bad = (
            "wake",
            "wake maybe",
            "fingerprint extra",
            "scan",
            "scan the file",
            "pick ../secret",
            "pick /etc/passwd",
            "pick a/b",
            "pick a file named ../secret",
            "pick a file named /etc/x",
        )
        for text in bad:
            with self.subTest(text=text):
                with self.assertRaises(ParseError):
                    parse_command(text)

    async def test_wake_and_wifi_dispatch_argv_and_messages(self) -> None:
        cases = (
            (
                "wake on",
                "wake.set",
                "Wake lock enabled.",
                ["termux-wake-lock"],
            ),
            (
                "wake off",
                "wake.set",
                "Wake lock disabled.",
                ["termux-wake-unlock"],
            ),
            (
                "wifi on",
                "wifi.set",
                "Wi-Fi turned ON.",
                ["termux-wifi-enable", "true"],
            ),
            (
                "wifi off",
                "wifi.set",
                "Wi-Fi turned OFF.",
                ["termux-wifi-enable", "false"],
            ),
            (
                "wifi",
                "wifi.get",
                "Wi-Fi: Home  signal -55 dBm  2412 MHz",
                ["termux-wifi-connectioninfo"],
            ),
        )
        for text, intent, message, expected_argv in cases:
            with self.subTest(text=text):
                platform = _real_platform()
                router = CommandRouter(platform)
                calls: list[list[str]] = []

                def fake_exec(*args, **kwargs):
                    argv = [str(arg) for arg in args]
                    calls.append(argv)
                    if argv == ["termux-wifi-connectioninfo"]:
                        return _FakeProc(
                            b'{"ssid": "Home", "rssi": -55, '
                            b'"frequency_mhz": 2412}'
                        )
                    # termux-wake-lock/unlock and termux-wifi-enable may
                    # print plain text or nothing at all.
                    return _FakeProc(b"ok\n")

                with patch(
                    "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
                    side_effect=fake_exec,
                ):
                    response = await router.execute_raw(text)
                self.assertTrue(response.ok, response.message)
                self.assertEqual(response.intent, intent)
                self.assertEqual(response.message, message)
                self.assertEqual(calls, [expected_argv])

    async def test_fingerprint_success_failure_and_timeout(self) -> None:
        platform = _real_platform()
        router = CommandRouter(platform)
        calls: list[list[str]] = []
        output = {
            "value": (
                b'{"errors": [], "failed_attempts": 0, '
                b'"auth_result": "AUTH_RESULT_SUCCESS"}'
            )
        }

        def fake_exec(*args, **kwargs):
            calls.append([str(arg) for arg in args])
            return _FakeProc(output["value"])

        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=fake_exec,
        ):
            success = await router.execute_raw("fingerprint")
        self.assertTrue(success.ok, success.message)
        self.assertEqual(success.intent, "fingerprint.auth")
        self.assertEqual(success.message, "Fingerprint verified.")
        self.assertEqual(calls, [["termux-fingerprint"]])

        calls.clear()
        output["value"] = (
            b'{"errors": ["cancel"], "failed_attempts": 1, '
            b'"auth_result": "AUTH_RESULT_FAILED"}'
        )
        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=fake_exec,
        ):
            failure = await router.execute_raw("verify my fingerprint")
        self.assertFalse(failure.ok)
        self.assertEqual(failure.message, "failed or cancelled")
        self.assertEqual(failure.error["code"], "failed")
        self.assertEqual(calls, [["termux-fingerprint"]])

        # Missing auth_result is also a failure, never a success.
        calls.clear()
        output["value"] = b'{"errors": ["no hardware"], "failed_attempts": 0}'
        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=fake_exec,
        ):
            missing = await router.execute_raw("fingerprint")
        self.assertFalse(missing.ok)
        self.assertEqual(missing.message, "failed or cancelled")

        # Fingerprint uses the 60 second slow timeout.
        proc = _FakeProc(timeout=True)
        platform = _real_platform()
        router = CommandRouter(platform)
        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            return_value=proc,
        ):
            timed_out = await router.execute_raw("fingerprint")
        self.assertFalse(timed_out.ok)
        self.assertTrue(proc.killed)
        self.assertTrue(proc.waited)
        self.assertIn("timed out after 60s: termux-fingerprint", timed_out.message)

    async def test_scan_paths_plain_output_and_missing_file(self) -> None:
        platform = _real_platform()
        router = CommandRouter(platform)
        calls: list[list[str]] = []

        def fake_exec(*args, **kwargs):
            argv = [str(arg) for arg in args]
            calls.append(argv)
            return _FakeProc(b"Finished scanning 1 file(s)\n")

        with tempfile.TemporaryDirectory() as tmp:
            spaced = os.path.join(tmp, "my photo.jpg")
            with open(spaced, "wb") as handle:
                handle.write(b"jpeg")
            tilde_file = os.path.join(tmp, "tilde file.txt")
            with open(tilde_file, "wb") as handle:
                handle.write(b"text")

            with patch.dict(os.environ, {"HOME": tmp}), patch(
                "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
                side_effect=fake_exec,
            ):
                quoted = await router.execute_raw(f'scan "{spaced}"')
                tilde = await router.execute_raw('scan "~/tilde file.txt"')
                smart = await router.execute_raw(f"scan the file {spaced}")

            self.assertTrue(quoted.ok, quoted.message)
            self.assertEqual(quoted.message, "Finished scanning 1 file(s)")
            self.assertEqual(calls[0], ["termux-media-scan", spaced])
            self.assertTrue(tilde.ok, tilde.message)
            self.assertEqual(calls[1], ["termux-media-scan", tilde_file])
            self.assertTrue(smart.ok, smart.message)
            self.assertEqual(calls[2], ["termux-media-scan", spaced])
            self.assertEqual(quoted.data["output"], "Finished scanning 1 file(s)")

            missing_path = os.path.join(tmp, "does-not-exist.jpg")
            calls.clear()
            with patch(
                "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
                side_effect=fake_exec,
            ):
                missing = await router.execute_raw(f"scan {missing_path}")
            self.assertFalse(missing.ok)
            self.assertEqual(missing.error["code"], "not_found")
            self.assertEqual(missing.message, f"File not found: {missing_path}")
            self.assertEqual(calls, [])

    async def test_pick_file_polls_until_stable_and_uses_expected_name(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            media_root = os.path.join(tmp, "media")
            platform = _real_platform()
            router = CommandRouter(platform)
            calls: list[list[str]] = []

            def fake_exec(*args, **kwargs):
                calls.append([str(arg) for arg in args])
                return _FakeProc(b"")

            def on_sleep(count: int, _delay: float) -> None:
                dest = calls[0][1]
                if count == 2:
                    with open(dest, "wb") as handle:
                        handle.write(b"a")
                elif count == 3:
                    with open(dest, "wb") as handle:
                        handle.write(b"ab")
                # Otherwise leave the file untouched so its size stabilises.

            driver = _SleepDriver(on_sleep)
            with patch(
                "jarvis_foss.platforms.termux._MEDIA_ROOT", media_root
            ), patch(
                "jarvis_foss.platforms.termux.asyncio.sleep", new=driver
            ), patch(
                "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
                side_effect=fake_exec,
            ):
                response = await router.execute_raw("pick a file")

            self.assertTrue(response.ok, response.message)
            self.assertEqual(response.intent, "file.pick")
            dest = os.path.join(media_root, calls[0][1].split(os.sep)[-1])
            self.assertEqual(calls, [["termux-storage-get", dest]])
            self.assertRegex(
                os.path.basename(dest), r"^picked_\d{8}-\d{6}$"
            )
            self.assertEqual(response.data["path"], dest)
            self.assertEqual(response.message, f"File picked: {dest}")
            # File appears after two polls, grows once, then stays stable 2s.
            self.assertGreaterEqual(driver.calls, 5)

    async def test_pick_explicit_name_success_and_no_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            media_root = os.path.join(tmp, "media")
            os.makedirs(media_root)
            platform = _real_platform()
            router = CommandRouter(platform)
            calls: list[list[str]] = []

            def fake_exec(*args, **kwargs):
                argv = [str(arg) for arg in args]
                calls.append(argv)
                if argv[0] == "termux-storage-get":
                    with open(argv[1], "wb") as handle:
                        handle.write(b"chosen")
                return _FakeProc(b"")

            with patch(
                "jarvis_foss.platforms.termux._MEDIA_ROOT", media_root
            ), patch(
                "jarvis_foss.platforms.termux.asyncio.sleep",
                new=_SleepDriver(),
            ), patch(
                "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
                side_effect=fake_exec,
            ):
                named = await router.execute_raw("pick report.txt")
                smart_named = await router.execute_raw(
                    "pick a file named notes.txt"
                )

            report = os.path.join(media_root, "report.txt")
            notes = os.path.join(media_root, "notes.txt")
            self.assertTrue(named.ok, named.message)
            self.assertEqual(named.message, f"File picked: {report}")
            self.assertTrue(smart_named.ok, smart_named.message)
            self.assertEqual(smart_named.message, f"File picked: {notes}")
            self.assertEqual(
                calls,
                [
                    ["termux-storage-get", report],
                    ["termux-storage-get", notes],
                ],
            )
            self.assertEqual(Path(report).read_bytes(), b"chosen")
            self.assertEqual(Path(notes).read_bytes(), b"chosen")

            # An existing destination is never overwritten and never invoked.
            calls.clear()
            before = Path(report).read_bytes()
            with patch(
                "jarvis_foss.platforms.termux._MEDIA_ROOT", media_root
            ), patch(
                "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
                side_effect=fake_exec,
            ):
                exists = await router.execute_raw("pick report.txt")
            self.assertFalse(exists.ok)
            self.assertEqual(exists.error["code"], "invalid_argument")
            self.assertIn("File already exists", exists.message)
            self.assertEqual(calls, [])
            self.assertEqual(Path(report).read_bytes(), before)

            # Platform method also rejects unsafe names directly.
            for bad_name in ("../secret", "/etc/passwd", "dir/file"):
                with self.subTest(name=bad_name):
                    with self.assertRaises(PlatformError) as ctx:
                        await platform.pick_file(bad_name)
                    self.assertEqual(ctx.exception.code, "invalid_argument")

    async def test_pick_timeout_messages(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            media_root = os.path.join(tmp, "media")
            platform = _real_platform()
            router = CommandRouter(platform)
            calls: list[list[str]] = []

            def fake_exec(*args, **kwargs):
                calls.append([str(arg) for arg in args])
                return _FakeProc(b"")

            driver = _SleepDriver()
            with patch(
                "jarvis_foss.platforms.termux._MEDIA_ROOT", media_root
            ), patch(
                "jarvis_foss.platforms.termux.asyncio.sleep", new=driver
            ), patch(
                "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
                side_effect=fake_exec,
            ):
                response = await router.execute_raw("pick")

            self.assertFalse(response.ok)
            self.assertEqual(response.message, "No file picked.")
            self.assertEqual(response.error["code"], "failed")
            self.assertEqual(driver.calls, 120)
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0][0], "termux-storage-get")

            # If termux-storage-get itself times out, report pick timeout too.
            proc = _FakeProc(timeout=True)
            with patch(
                "jarvis_foss.platforms.termux._MEDIA_ROOT", media_root
            ), patch(
                "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
                return_value=proc,
            ):
                timed_out = await router.execute_raw("pick")
            self.assertFalse(timed_out.ok)
            self.assertEqual(timed_out.message, "No file picked.")
            self.assertTrue(proc.killed)

    async def test_new_intent_typos_require_confirmation_before_running(self) -> None:
        cases = (
            (
                "wakelokc on",
                "Did you mean: wakelock on?",
                "wake.set",
                ["termux-wake-lock"],
            ),
            (
                "wirelss on",
                "Did you mean: wireless on?",
                "wifi.set",
                ["termux-wifi-enable", "true"],
            ),
            (
                "fingerpritn",
                "Did you mean: fingerprint?",
                "fingerprint.auth",
                ["termux-fingerprint"],
            ),
            (
                "resacn README.md",
                "Did you mean: rescan README.md?",
                "file.scan",
                ["termux-media-scan", "README.md"],
            ),
        )
        for typo, prompt_text, intent, expected_argv in cases:
            with self.subTest(typo=typo):
                platform = _real_platform()
                router = CommandRouter(platform)
                calls: list[list[str]] = []

                def fake_exec(*args, **kwargs):
                    argv = [str(arg) for arg in args]
                    calls.append(argv)
                    if argv and argv[0] == "termux-fingerprint":
                        return _FakeProc(
                            b'{"errors": [], "failed_attempts": 0, '
                            b'"auth_result": "AUTH_RESULT_SUCCESS"}'
                        )
                    if argv and argv[0] == "termux-media-scan":
                        return _FakeProc(b"Finished scanning 1 file(s)\n")
                    return _FakeProc()

                with patch(
                    "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
                    side_effect=fake_exec,
                ):
                    prompt = await router.execute_raw(typo)
                    self.assertEqual(prompt.message, prompt_text)
                    self.assertEqual(calls, [])
                    confirmed = await router.execute_raw("yes")
                self.assertTrue(confirmed.ok, confirmed.message)
                self.assertEqual(confirmed.intent, intent)
                self.assertEqual(calls, [expected_argv])

        # Pick typo also confirms first, then runs only after yes.
        with tempfile.TemporaryDirectory() as tmp:
            media_root = os.path.join(tmp, "media")
            platform = _real_platform()
            router = CommandRouter(platform)
            calls: list[list[str]] = []

            def fake_exec(*args, **kwargs):
                argv = [str(arg) for arg in args]
                calls.append(argv)
                if argv and argv[0] == "termux-storage-get":
                    with open(argv[1], "wb") as handle:
                        handle.write(b"picked")
                return _FakeProc()

            with patch(
                "jarvis_foss.platforms.termux._MEDIA_ROOT", media_root
            ), patch(
                "jarvis_foss.platforms.termux.asyncio.sleep",
                new=_SleepDriver(),
            ), patch(
                "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
                side_effect=fake_exec,
            ):
                prompt = await router.execute_raw("seelct a file")
                self.assertEqual(
                    prompt.message, "Did you mean: select a file?"
                )
                self.assertEqual(calls, [])
                confirmed = await router.execute_raw("yes")
            self.assertTrue(confirmed.ok, confirmed.message)
            self.assertEqual(confirmed.intent, "file.pick")
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0][0], "termux-storage-get")

    def test_help_lists_new_commands_within_40_columns(self) -> None:
        for line in HELP_TEXT.splitlines():
            self.assertLessEqual(len(line), 40, line)
        for needle in (
            "wifi on|off",
            "wake on|off",
            "fingerprint",
            "scan <file>",
            "pick [name]",
        ):
            self.assertIn(needle, HELP_TEXT)


if __name__ == "__main__":
    unittest.main()
