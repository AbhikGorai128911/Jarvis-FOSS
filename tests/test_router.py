"""Unit tests for the command router with FakePlatform (offline, no hardware)."""

import asyncio
import unittest

from jarvis_foss.core.router import CommandRouter
from jarvis_foss.platforms.base import MissingTermuxAPIError, PlatformError
from tests.fake_platform import FakePlatform


def run(coro):
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


class TestRouter(unittest.TestCase):
    def test_help(self):
        router = CommandRouter(FakePlatform())
        result = run(router.execute("help"))
        self.assertTrue(result.ok)
        self.assertIn("Available commands:", result.message)

    def test_clear(self):
        router = CommandRouter(FakePlatform())
        result = run(router.execute("clear"))
        self.assertTrue(result.ok)
        self.assertEqual(result.action, "clear")

    def test_exit(self):
        router = CommandRouter(FakePlatform())
        result = run(router.execute("exit"))
        self.assertTrue(result.ok)
        self.assertEqual(result.action, "exit")

    def test_battery(self):
        router = CommandRouter(FakePlatform())
        result = run(router.execute("battery"))
        self.assertTrue(result.ok)
        self.assertIn("Battery: 50%", result.message)
        self.assertIsNotNone(result.battery)
        self.assertEqual(result.battery.percentage, 50)

    def test_torch_on_off(self):
        platform = FakePlatform()
        router = CommandRouter(platform)
        result = run(router.execute("torch on"))
        self.assertTrue(result.ok)
        self.assertEqual(result.message, "Torch turned ON.")
        self.assertEqual(platform.torch_calls, [True])

        platform = FakePlatform()
        router = CommandRouter(platform)
        result = run(router.execute("torch off"))
        self.assertTrue(result.ok)
        self.assertEqual(result.message, "Torch turned OFF.")
        self.assertEqual(platform.torch_calls, [False])

    def test_battery_platform_error(self):
        platform = FakePlatform(raise_on_battery=MissingTermuxAPIError("no api"))
        router = CommandRouter(platform)
        result = run(router.execute("battery"))
        self.assertFalse(result.ok)
        self.assertIn("no api", result.message)

    def test_torch_platform_error(self):
        platform = FakePlatform(raise_on_torch=PlatformError("torch failed"))
        router = CommandRouter(platform)
        result = run(router.execute("torch on"))
        self.assertFalse(result.ok)
        self.assertIn("torch failed", result.message)

    def test_unknown_command(self):
        router = CommandRouter(FakePlatform())
        result = run(router.execute("bogus"))
        self.assertFalse(result.ok)
        self.assertIn("Unknown command", result.message)

    def test_bad_args(self):
        router = CommandRouter(FakePlatform())
        result = run(router.execute("torch toggle"))
        self.assertFalse(result.ok)
        self.assertIn("Usage:", result.message)

    def test_core_has_no_termux_or_ui_imports(self):
        """Boundary rule: core modules must not import textual or Termux packages."""
        import importlib

        import jarvis_foss.core.models as models
        import jarvis_foss.core.parser as parser_mod
        import jarvis_foss.core.router as router

        for module in (models, parser_mod, router):
            src = importlib.import_module(module.__name__).__file__
            with open(src) as fh:
                for line in fh:
                    stripped = line.strip()
                    if stripped.startswith("import ") or stripped.startswith("from "):
                        self.assertNotIn("textual", stripped)
                        self.assertNotIn("termux", stripped.lower())


if __name__ == "__main__":
    unittest.main()
