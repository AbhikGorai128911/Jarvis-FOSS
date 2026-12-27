"""Unit tests for the v0.1 backend command parser (pure stdlib, offline).

The parser now returns a validated Request envelope. App commands
(/help, /clear, /exit) are not backend commands and raise ParseError.
"""

import unittest

from jarvis_foss.core.envelope import Request
from jarvis_foss.core.parser import ParseError, parse_command


class TestParser(unittest.TestCase):
    def test_battery(self):
        req = parse_command("battery")
        self.assertIsInstance(req, Request)
        self.assertEqual(req.intent, "battery.get")
        self.assertEqual(req.args, {})
        self.assertEqual(req.source["text"], "battery")
        self.assertEqual(req.source["match"], "exact")
        self.assertEqual(req.v, 1)
        self.assertEqual(req.type, "request")
        self.assertFalse(req.confirm)

    def test_torch_on_off(self):
        req = parse_command("torch on")
        self.assertEqual(req.intent, "torch.set")
        self.assertEqual(req.args, {"enabled": True})

        req = parse_command("torch off")
        self.assertEqual(req.intent, "torch.set")
        self.assertEqual(req.args, {"enabled": False})

    def test_empty_command(self):
        with self.assertRaises(ParseError):
            parse_command("")
        with self.assertRaises(ParseError):
            parse_command("   ")

    def test_bad_args_rejected(self):
        with self.assertRaises(ParseError):
            parse_command("battery extra")
        with self.assertRaises(ParseError):
            parse_command("torch")
        with self.assertRaises(ParseError):
            parse_command("toggle")

    def test_unknown_command(self):
        # Former app commands are unknown without "/".
        for name in ("help", "clear", "exit"):
            with self.assertRaises(ParseError):
                parse_command(name)
        with self.assertRaises(ParseError):
            parse_command("bogus")

    def test_case_insensitive(self):
        req = parse_command("BATTERY")
        self.assertEqual(req.intent, "battery.get")
        req = parse_command("TORCH ON")
        self.assertEqual(req.intent, "torch.set")
        self.assertEqual(req.args, {"enabled": True})

    # --- clip ---
    def test_clip_get(self):
        req = parse_command("clip get")
        self.assertEqual(req.intent, "clipboard.get")
        self.assertEqual(req.args, {})

    def test_clip_set_preserves_case(self):
        req = parse_command("clip set Hello World")
        self.assertEqual(req.intent, "clipboard.set")
        self.assertEqual(req.args, {"text": "Hello World"})

    def test_clip_set_mixed_case(self):
        req = parse_command("clip set HeLLo WoRLD")
        self.assertEqual(req.args, {"text": "HeLLo WoRLD"})

    def test_clip_set_no_text(self):
        with self.assertRaises(ParseError):
            parse_command("clip set")
        with self.assertRaises(ParseError):
            parse_command("clip set   ")

    def test_clip_unknown_subcommand(self):
        with self.assertRaises(ParseError):
            parse_command("clip delete")

    # --- volume ---
    def test_volume_no_args(self):
        req = parse_command("volume")
        self.assertEqual(req.intent, "volume.get")
        self.assertEqual(req.args, {})

    def test_volume_set(self):
        req = parse_command("volume music 7")
        self.assertEqual(req.intent, "volume.set")
        self.assertEqual(req.args, {"stream": "music", "level": 7})

    def test_volume_level_defaults_to_music(self):
        req = parse_command("volume 7")
        self.assertEqual(req.intent, "volume.set")
        self.assertEqual(req.args, {"stream": "music", "level": 7})

    def test_volume_media_alias(self):
        req = parse_command("volume media 5")
        self.assertEqual(req.intent, "volume.set")
        self.assertEqual(req.args, {"stream": "music", "level": 5})

    def test_volume_invalid_stream(self):
        with self.assertRaises(ParseError):
            parse_command("volume foo 5")

    def test_volume_invalid_level(self):
        with self.assertRaises(ParseError):
            parse_command("volume music loud")
        with self.assertRaises(ParseError):
            parse_command("volume music -1")

    def test_volume_case_insensitive_stream(self):
        req = parse_command("VOLUME MUSIC 7")
        self.assertEqual(req.args, {"stream": "music", "level": 7})

    # --- brightness ---
    def test_brightness_valid(self):
        req = parse_command("brightness 128")
        self.assertEqual(req.intent, "brightness.set")
        self.assertEqual(req.args, {"level": 128})

    def test_brightness_zero_and_max(self):
        req = parse_command("brightness 0")
        self.assertEqual(req.args, {"level": 0})
        req = parse_command("brightness 255")
        self.assertEqual(req.args, {"level": 255})

    def test_brightness_out_of_range(self):
        with self.assertRaises(ParseError):
            parse_command("brightness -1")
        with self.assertRaises(ParseError):
            parse_command("brightness 256")
        with self.assertRaises(ParseError):
            parse_command("brightness abc")

    # --- no-arg commands ---
    def test_vibrate(self):
        req = parse_command("vibrate")
        self.assertEqual(req.intent, "vibrate")
        self.assertEqual(req.args, {"seconds": 1})

    def test_vibrate_seconds(self):
        req = parse_command("vibrate 3")
        self.assertEqual(req.intent, "vibrate")
        self.assertEqual(req.args, {"seconds": 3})

    def test_vibrate_seconds_out_of_range(self):
        with self.assertRaises(ParseError):
            parse_command("vibrate 0")
        with self.assertRaises(ParseError):
            parse_command("vibrate 11")

    def test_wifi(self):
        req = parse_command("wifi")
        self.assertEqual(req.intent, "wifi.get")
        self.assertEqual(req.args, {})

    def test_location(self):
        req = parse_command("location")
        self.assertEqual(req.intent, "location.get")
        self.assertEqual(req.args, {})

    # --- text commands preserve capitalisation ---
    def test_toast_preserves_case(self):
        req = parse_command("toast Hello World")
        self.assertEqual(req.intent, "toast.show")
        self.assertEqual(req.args, {"text": "Hello World"})

    def test_notify_preserves_case(self):
        req = parse_command("notify My Title")
        self.assertEqual(req.intent, "notification.show")
        self.assertEqual(req.args, {"text": "My Title"})

    def test_say_preserves_case(self):
        req = parse_command("say HeLLo")
        self.assertEqual(req.intent, "speech.say")
        self.assertEqual(req.args, {"text": "HeLLo"})

    def test_text_command_no_text(self):
        for name in ("toast", "notify", "say"):
            with self.assertRaises(ParseError):
                parse_command(name)


if __name__ == "__main__":
    unittest.main()
