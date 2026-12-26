"""Unit tests for TermuxPlatform without real hardware (offline)."""

import asyncio
import unittest
from unittest.mock import MagicMock, patch

from jarvis_foss.platforms.base import MissingTermuxAPIError, PlatformError
from jarvis_foss.platforms.termux import TermuxPlatform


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


def _platform_with_tools():
    """Build a TermuxPlatform pretending the Termux:API binaries exist."""
    with patch(
        "jarvis_foss.platforms.termux.shutil.which",
        return_value="/data/data/com.termux/files/usr/bin/termux-battery-status",
    ):
        return TermuxPlatform()


class TestTermuxPlatform(unittest.TestCase):
    def test_missing_command_raises_clear_error(self):
        with patch(
            "jarvis_foss.platforms.termux.shutil.which",
            return_value=None,
        ):
            platform = TermuxPlatform()
            self.assertTrue(platform._missing_tools)
            with self.assertRaises(MissingTermuxAPIError) as ctx:
                run(platform.get_battery())
            text = str(ctx.exception)
            self.assertIn("termux-api", text)
            self.assertIn("Termux:API", text)

    def test_timeout_kills_subprocess_and_mentions_both(self):
        proc = _FakeProc(timeout=True)
        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            return_value=proc,
        ):
            platform = _platform_with_tools()
            with self.assertRaises(MissingTermuxAPIError) as ctx:
                run(platform.get_battery())
            self.assertTrue(proc.killed, "subprocess must be killed on timeout")
            self.assertTrue(proc.waited)
            text = str(ctx.exception)
            self.assertIn("termux-api", text)
            self.assertIn("Termux:API", text)

    def test_bad_json_raises_platform_error(self):
        proc = _FakeProc(stdout=b"{not valid json", returncode=0)
        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            return_value=proc,
        ):
            platform = _platform_with_tools()
            with self.assertRaises(PlatformError) as ctx:
                run(platform.get_battery())
            self.assertIn("invalid JSON", str(ctx.exception))

    def test_json_error_key_raises_platform_error(self):
        """Termux:API returning {"error": ...} with exit 0 must raise PlatformError."""
        proc = _FakeProc(
            stdout=b'{"error": "Need WRITE_SETTINGS permission"}', returncode=0
        )
        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            return_value=proc,
        ):
            platform = _platform_with_tools()
            with self.assertRaises(PlatformError) as ctx:
                run(platform.set_brightness(128))
            self.assertIn("Need WRITE_SETTINGS permission", str(ctx.exception))

    def test_nonzero_returncode_raises_platform_error(self):
        proc = _FakeProc(stdout=b"", stderr=b"permission denied", returncode=1)
        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            return_value=proc,
        ):
            platform = _platform_with_tools()
            with self.assertRaises(PlatformError):
                run(platform.get_battery())


if __name__ == "__main__":
    unittest.main()
