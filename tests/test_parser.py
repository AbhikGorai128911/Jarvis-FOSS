"""Unit tests for the v0.1 backend command parser (pure stdlib, offline).

help, clear and exit are no longer backend commands. Typed without a leading
"/" they are unknown commands. Only battery, torch, clip, volume, brightness,
vibrate, toast, notify, say, wifi and location are supported here.
"""

import unittest

from jarvis_foss.core.parser import ParseError, parse_command


class TestParser(unittest.TestCase):
    def test_battery(self):
        cmd = parse_command("battery")
        self.assertEqual(cmd.name, "battery")
        self.assertEqual(cmd.args, ())
        self.assertEqual(cmd.raw, "battery")

    def test_torch_on_off(self):
        cmd = parse_command("torch on")
        self.assertEqual(cmd.name, "torch")
        self.assertEqual(cmd.args, ("on",))

        cmd = parse_command("torch off")
        self.assertEqual(cmd.name, "torch")
        self.assertEqual(cmd.args, ("off",))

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
        cmd = parse_command("BATTERY")
        self.assertEqual(cmd.name, "battery")
        cmd = parse_command("TORCH ON")
        self.assertEqual(cmd.name, "torch")
        self.assertEqual(cmd.args, ("on",))

    # --- clip ---
    def test_clip_get(self):
        cmd = parse_command("clip get")
        self.assertEqual(cmd.name, "clip")
        self.assertEqual(cmd.args, ("get",))

    def test_clip_set_preserves_case(self):
        cmd = parse_command("clip set Hello World")
        self.assertEqual(cmd.name, "clip")
        self.assertEqual(cmd.args, ("set", "Hello World"))

    def test_clip_set_mixed_case(self):
        cmd = parse_command("clip set HeLLo WoRLD")
        self.assertEqual(cmd.args, ("set", "HeLLo WoRLD"))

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
        cmd = parse_command("volume")
        self.assertEqual(cmd.name, "volume")
        self.assertEqual(cmd.args, ())

    def test_volume_set(self):
        cmd = parse_command("volume music 7")
        self.assertEqual(cmd.name, "volume")
        self.assertEqual(cmd.args, ("music", "7"))

    def test_volume_level_defaults_to_music(self):
        cmd = parse_command("volume 7")
        self.assertEqual(cmd.name, "volume")
        self.assertEqual(cmd.args, ("music", "7"))

    def test_volume_media_alias(self):
        cmd = parse_command("volume media 5")
        self.assertEqual(cmd.name, "volume")
        self.assertEqual(cmd.args, ("music", "5"))

    def test_volume_invalid_stream(self):
        with self.assertRaises(ParseError):
            parse_command("volume foo 5")

    def test_volume_invalid_level(self):
        with self.assertRaises(ParseError):
            parse_command("volume music loud")
        with self.assertRaises(ParseError):
            parse_command("volume music -1")

    def test_volume_case_insensitive_stream(self):
        cmd = parse_command("VOLUME MUSIC 7")
        self.assertEqual(cmd.args, ("music", "7"))

    # --- brightness ---
    def test_brightness_valid(self):
        cmd = parse_command("brightness 128")
        self.assertEqual(cmd.name, "brightness")
        self.assertEqual(cmd.args, ("128",))

    def test_brightness_zero_and_max(self):
        cmd = parse_command("brightness 0")
        self.assertEqual(cmd.args, ("0",))
        cmd = parse_command("brightness 255")
        self.assertEqual(cmd.args, ("255",))

    def test_brightness_out_of_range(self):
        with self.assertRaises(ParseError):
            parse_command("brightness -1")
        with self.assertRaises(ParseError):
            parse_command("brightness 256")
        with self.assertRaises(ParseError):
            parse_command("brightness abc")

    # --- no-arg commands ---
    def test_vibrate(self):
        cmd = parse_command("vibrate")
        self.assertEqual(cmd.name, "vibrate")
        self.assertEqual(cmd.args, ())

    def test_vibrate_seconds(self):
        cmd = parse_command("vibrate 3")
        self.assertEqual(cmd.name, "vibrate")
        self.assertEqual(cmd.args, ("3",))

    def test_vibrate_seconds_out_of_range(self):
        with self.assertRaises(ParseError):
            parse_command("vibrate 0")
        with self.assertRaises(ParseError):
            parse_command("vibrate 11")

    def test_wifi(self):
        cmd = parse_command("wifi")
        self.assertEqual(cmd.name, "wifi")
        self.assertEqual(cmd.args, ())

    def test_location(self):
        cmd = parse_command("location")
        self.assertEqual(cmd.name, "location")
        self.assertEqual(cmd.args, ())

    # --- text commands preserve capitalisation ---
    def test_toast_preserves_case(self):
        cmd = parse_command("toast Hello World")
        self.assertEqual(cmd.name, "toast")
        self.assertEqual(cmd.args, ("Hello World",))

    def test_notify_preserves_case(self):
        cmd = parse_command("notify My Title")
        self.assertEqual(cmd.name, "notify")
        self.assertEqual(cmd.args, ("My Title",))

    def test_say_preserves_case(self):
        cmd = parse_command("say HeLLo")
        self.assertEqual(cmd.name, "say")
        self.assertEqual(cmd.args, ("HeLLo",))

    def test_text_command_no_text(self):
        for name in ("toast", "notify", "say"):
            with self.assertRaises(ParseError):
                parse_command(name)


if __name__ == "__main__":
    unittest.main()
