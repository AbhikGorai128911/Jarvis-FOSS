"""Unit tests for the v0.1 command parser (pure stdlib, offline)."""

import unittest

from jarvis_foss.core.parser import ParseError, parse_command


class TestParser(unittest.TestCase):
    def test_help_clear_exit_battery(self):
        for name in ("help", "clear", "exit", "battery"):
            cmd = parse_command(name)
            self.assertEqual(cmd.name, name)
            self.assertEqual(cmd.args, ())
            self.assertEqual(cmd.raw, name)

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
            parse_command("help extra")
        with self.assertRaises(ParseError):
            parse_command("battery extra")
        with self.assertRaises(ParseError):
            parse_command("torch")
        with self.assertRaises(ParseError):
            parse_command("toggle")

    def test_unknown_command(self):
        with self.assertRaises(ParseError):
            parse_command("bogus")

    def test_case_insensitive(self):
        cmd = parse_command("HELP")
        self.assertEqual(cmd.name, "help")
        cmd = parse_command("Torch ON")
        self.assertEqual(cmd.name, "torch")
        self.assertEqual(cmd.args, ("on",))


if __name__ == "__main__":
    unittest.main()
