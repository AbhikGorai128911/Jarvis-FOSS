"""Regression tests for the four parser cases fixed in v0.8."""

from __future__ import annotations

import unittest

from jarvis_foss.core.parser import ParseError, parse_command


class TestParserFixes(unittest.TestCase):
    def test_pick_back_up_with_music_resumes_media(self) -> None:
        request = parse_command("pick back up with the music")
        self.assertEqual(request.intent, "media.resume")
        self.assertEqual(request.args, {})
        self.assertEqual(request.source["match"], "smart")

    def test_open_file_picker_so_i_can_select_screenshot(self) -> None:
        request = parse_command(
            "open the file picker so I can select screenshot"
        )
        self.assertEqual(request.intent, "file.pick")
        self.assertIsNone(request.args.get("name"))
        self.assertEqual(request.source["match"], "smart")

    def test_open_text_message_to_dad_starts_sms(self) -> None:
        request = parse_command("open a text message to Dad")
        self.assertEqual(request.intent, "sms.request")
        self.assertEqual(request.args["target"], "Dad")
        self.assertEqual(request.source["match"], "exact")

    def test_calendar_reminder_request_fails_safely(self) -> None:
        with self.assertRaises(ParseError) as cm:
            parse_command("add a reminder to my calender for tommorow work")
        self.assertEqual(cm.exception.code, "unknown_request")


if __name__ == "__main__":
    unittest.main()
