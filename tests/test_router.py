"""Unit tests for the command router with FakePlatform (offline, no hardware).

App commands (/help, /clear, /exit) are handled by the TUI itself and never
reach this router.
"""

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
    def test_battery(self):
        router = CommandRouter(FakePlatform())
        result = run(router.execute_raw("battery"))
        self.assertTrue(result.ok)
        self.assertIn("Battery: 50%", result.message)
        self.assertIsNotNone(result.battery)
        self.assertEqual(result.battery.percentage, 50)

    def test_torch_on_off(self):
        platform = FakePlatform()
        router = CommandRouter(platform)
        result = run(router.execute_raw("torch on"))
        self.assertTrue(result.ok)
        self.assertEqual(result.message, "Torch turned ON.")
        self.assertEqual(platform.torch_calls, [True])

        platform = FakePlatform()
        router = CommandRouter(platform)
        result = run(router.execute_raw("torch off"))
        self.assertTrue(result.ok)
        self.assertEqual(result.message, "Torch turned OFF.")
        self.assertEqual(platform.torch_calls, [False])

    def test_battery_platform_error(self):
        platform = FakePlatform(raise_on_battery=MissingTermuxAPIError("no api"))
        router = CommandRouter(platform)
        result = run(router.execute_raw("battery"))
        self.assertFalse(result.ok)
        self.assertIn("no api", result.message)

    def test_torch_platform_error(self):
        platform = FakePlatform(raise_on_torch=PlatformError("torch failed"))
        router = CommandRouter(platform)
        result = run(router.execute_raw("torch on"))
        self.assertFalse(result.ok)
        self.assertIn("torch failed", result.message)

    def test_unknown_command(self):
        router = CommandRouter(FakePlatform())
        result = run(router.execute_raw("bogus"))
        self.assertFalse(result.ok)
        self.assertIn("Unknown command", result.message)
        self.assertIn("/help", result.message)

    def test_former_app_commands_are_unknown(self):
        router = CommandRouter(FakePlatform())
        for name in ("help", "clear", "exit"):
            result = run(router.execute_raw(name))
            self.assertFalse(result.ok)
            self.assertIn("Unknown command", result.message)
            self.assertIn("/help", result.message)

    def test_bad_args(self):
        router = CommandRouter(FakePlatform())
        result = run(router.execute_raw("torch toggle"))
        self.assertFalse(result.ok)
        self.assertIn("Usage:", result.message)

    # --- clip ---
    def test_clip_get(self):
        router = CommandRouter(FakePlatform())
        result = run(router.execute_raw("clip get"))
        self.assertTrue(result.ok)
        self.assertEqual(result.message, "Clipboard: ")

    def test_clip_set(self):
        platform = FakePlatform()
        router = CommandRouter(platform)
        result = run(router.execute_raw("clip set Hello World"))
        self.assertTrue(result.ok)
        self.assertEqual(result.message, "Clipboard set.")
        self.assertEqual(platform.clipboard_text, "Hello World")

    def test_clip_set_preserves_case(self):
        platform = FakePlatform()
        router = CommandRouter(platform)
        result = run(router.execute_raw("clip set HeLLo WoRLD"))
        self.assertTrue(result.ok)
        self.assertEqual(platform.clipboard_text, "HeLLo WoRLD")

    def test_clip_platform_error(self):
        platform = FakePlatform(raise_on_clipboard=PlatformError("clip failed"))
        router = CommandRouter(platform)
        result = run(router.execute_raw("clip get"))
        self.assertFalse(result.ok)
        self.assertIn("clip failed", result.message)

    # --- volume ---
    def test_volume_get(self):
        router = CommandRouter(FakePlatform())
        result = run(router.execute_raw("volume"))
        self.assertTrue(result.ok)
        self.assertIn("Music: 7/15", result.message)

    def test_volume_set(self):
        platform = FakePlatform()
        router = CommandRouter(platform)
        result = run(router.execute_raw("volume music 7"))
        self.assertTrue(result.ok)
        self.assertEqual(result.message, "Volume music set to 7.")
        self.assertEqual(platform.volume_set_calls, [("music", 7)])

    def test_volume_level_defaults_to_music(self):
        platform = FakePlatform()
        router = CommandRouter(platform)
        result = run(router.execute_raw("volume 7"))
        self.assertTrue(result.ok)
        self.assertEqual(result.message, "Volume music set to 7.")
        self.assertEqual(platform.volume_set_calls, [("music", 7)])

    def test_volume_media_alias(self):
        platform = FakePlatform()
        router = CommandRouter(platform)
        result = run(router.execute_raw("volume media 5"))
        self.assertTrue(result.ok)
        self.assertEqual(result.message, "Volume music set to 5.")
        self.assertEqual(platform.volume_set_calls, [("music", 5)])

    def test_volume_platform_error(self):
        platform = FakePlatform(raise_on_volume=PlatformError("volume failed"))
        router = CommandRouter(platform)
        result = run(router.execute_raw("volume music 7"))
        self.assertFalse(result.ok)
        self.assertIn("volume failed", result.message)

    # --- brightness ---
    def test_brightness_set(self):
        platform = FakePlatform()
        router = CommandRouter(platform)
        result = run(router.execute_raw("brightness 128"))
        self.assertTrue(result.ok)
        self.assertEqual(result.message, "Brightness set to 128.")
        self.assertEqual(platform.brightness_set_calls, [128])

    def test_brightness_platform_error(self):
        platform = FakePlatform(raise_on_brightness=PlatformError("brightness failed"))
        router = CommandRouter(platform)
        result = run(router.execute_raw("brightness 128"))
        self.assertFalse(result.ok)
        self.assertIn("brightness failed", result.message)

    # --- vibrate ---
    def test_vibrate(self):
        platform = FakePlatform()
        router = CommandRouter(platform)
        result = run(router.execute_raw("vibrate"))
        self.assertTrue(result.ok)
        self.assertEqual(result.message, "Device vibrated for 1s.")
        self.assertEqual(platform.vibrate_calls, 1)
        self.assertEqual(platform.vibrate_seconds_calls, [1])

    def test_vibrate_with_seconds(self):
        platform = FakePlatform()
        router = CommandRouter(platform)
        result = run(router.execute_raw("vibrate 3"))
        self.assertTrue(result.ok)
        self.assertEqual(result.message, "Device vibrated for 3s.")
        self.assertEqual(platform.vibrate_calls, 1)
        self.assertEqual(platform.vibrate_seconds_calls, [3])

    def test_vibrate_platform_error(self):
        platform = FakePlatform(raise_on_vibrate=PlatformError("vibrate failed"))
        router = CommandRouter(platform)
        result = run(router.execute_raw("vibrate"))
        self.assertFalse(result.ok)
        self.assertIn("vibrate failed", result.message)

    # --- toast ---
    def test_toast(self):
        platform = FakePlatform()
        router = CommandRouter(platform)
        result = run(router.execute_raw("toast Hello World"))
        self.assertTrue(result.ok)
        self.assertEqual(result.message, "Toast shown.")
        self.assertEqual(platform.toast_texts, ["Hello World"])

    def test_toast_preserves_case(self):
        platform = FakePlatform()
        router = CommandRouter(platform)
        result = run(router.execute_raw("toast HeLLo WoRLD"))
        self.assertTrue(result.ok)
        self.assertEqual(platform.toast_texts, ["HeLLo WoRLD"])

    # --- notify ---
    def test_notify(self):
        platform = FakePlatform()
        router = CommandRouter(platform)
        result = run(router.execute_raw("notify My Title"))
        self.assertTrue(result.ok)
        self.assertEqual(result.message, "Notification shown.")
        self.assertEqual(platform.notify_texts, ["My Title"])

    def test_notify_preserves_case(self):
        platform = FakePlatform()
        router = CommandRouter(platform)
        result = run(router.execute_raw("notify My Title"))
        self.assertTrue(result.ok)
        self.assertEqual(platform.notify_texts, ["My Title"])

    # --- say ---
    def test_say(self):
        platform = FakePlatform()
        router = CommandRouter(platform)
        result = run(router.execute_raw("say Hello World"))
        self.assertTrue(result.ok)
        self.assertEqual(result.message, "Spoken.")
        self.assertEqual(platform.speak_texts, ["Hello World"])

    def test_say_preserves_case(self):
        platform = FakePlatform()
        router = CommandRouter(platform)
        result = run(router.execute_raw("say HeLLo WoRLD"))
        self.assertTrue(result.ok)
        self.assertEqual(platform.speak_texts, ["HeLLo WoRLD"])

    def test_say_platform_error(self):
        platform = FakePlatform(raise_on_speak=PlatformError("tts failed"))
        router = CommandRouter(platform)
        result = run(router.execute_raw("say hello"))
        self.assertFalse(result.ok)
        self.assertIn("tts failed", result.message)

    # --- wifi ---
    def test_wifi(self):
        router = CommandRouter(FakePlatform())
        result = run(router.execute_raw("wifi"))
        self.assertTrue(result.ok)
        self.assertIn("SSID: MyNetwork", result.message)

    def test_wifi_platform_error(self):
        platform = FakePlatform(raise_on_wifi=PlatformError("wifi failed"))
        router = CommandRouter(platform)
        result = run(router.execute_raw("wifi"))
        self.assertFalse(result.ok)
        self.assertIn("wifi failed", result.message)

    # --- location ---
    def test_location(self):
        router = CommandRouter(FakePlatform())
        result = run(router.execute_raw("location"))
        self.assertTrue(result.ok)
        self.assertIn("Latitude: -26.2041", result.message)

    def test_location_platform_error(self):
        platform = FakePlatform(raise_on_location=PlatformError("location failed"))
        router = CommandRouter(platform)
        result = run(router.execute_raw("location"))
        self.assertFalse(result.ok)
        self.assertIn("location failed", result.message)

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
