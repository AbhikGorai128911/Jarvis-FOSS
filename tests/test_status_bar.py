"""Unit and headless tests for the fixed one-row top status bar."""

from __future__ import annotations

import asyncio
import importlib.util
import re
import unittest
from datetime import datetime
from unittest.mock import patch

from jarvis_foss.core.models import BatteryInfo
from jarvis_foss.tui.app import JarvisApp
from jarvis_foss.tui.screens import ORB_FLY_DURATION, ORB_PLAY_DURATION
from jarvis_foss.tui.widgets import (
    STATUS_BAR_HEIGHT,
    STATUS_TITLE,
    StatusBar,
    build_status_bar_text,
    format_clock,
)
from tests.fake_platform import FakePlatform


async def wait_until(predicate, timeout: float = 2.5) -> None:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while not predicate():
        if loop.time() >= deadline:
            raise AssertionError("Timed out waiting for condition")
        await asyncio.sleep(0.01)


class TestStatusBarUnit(unittest.TestCase):
    def test_clock_format(self):
        self.assertEqual(format_clock(datetime(2026, 12, 31, 11, 30)), "11.30")
        self.assertEqual(format_clock(datetime(2026, 1, 5, 9, 5)), "09.05")

    def test_one_row_clock_left_and_wordmark_centered(self):
        for cols in (56, 40):
            with self.subTest(cols=cols):
                # Content area excludes the 1-column accent border and the
                # one-column padding on each side.
                width = cols - 3
                text = build_status_bar_text(
                    width,
                    clock="11.30",
                    reveal="full",
                )
                rows = text.plain.splitlines()
                self.assertEqual(len(rows), STATUS_BAR_HEIGHT)
                self.assertEqual(len(rows[0]), width)
                self.assertEqual(rows[0][:5], "11.30")
                self.assertNotIn("CPU", text.plain)
                self.assertNotIn("RAM", text.plain)
                index = rows[0].index(STATUS_TITLE)
                left = index
                right = width - (index + len(STATUS_TITLE))
                self.assertLessEqual(abs(left - right), 1)
                # The clock and wordmark do not overlap.
                self.assertGreater(index, 6)
                self.assertEqual(rows[0].count(STATUS_TITLE), 1)

    def test_clock_visible_title_hidden_until_full_reveal(self):
        width = 53
        for reveal in ("hidden", "wordmark", "partial", "anything"):
            with self.subTest(reveal=reveal):
                text = build_status_bar_text(
                    width, clock="11.30", reveal=reveal
                )
                rows = text.plain.splitlines()
                self.assertEqual(len(rows), 1)
                self.assertEqual(len(rows[0]), width)
                self.assertTrue(rows[0].startswith("11.30"))
                self.assertNotIn(STATUS_TITLE, rows[0])
                self.assertNotIn("JAR", rows[0])
                self.assertEqual(rows[0].rstrip(), "11.30")

    def test_cpu_ram_reader_and_widget_fields_are_gone(self):
        self.assertIsNone(
            importlib.util.find_spec("jarvis_foss.platforms.system_stats")
        )
        platform = FakePlatform()
        self.assertFalse(hasattr(platform, "create_system_stats_reader"))
        self.assertFalse(hasattr(platform, "stats_readers"))
        bar = StatusBar()
        self.assertFalse(hasattr(bar, "cpu_percent"))
        self.assertFalse(hasattr(bar, "ram_percent"))

    def test_transition_constants_are_named_and_visible(self):
        self.assertEqual(ORB_PLAY_DURATION, 1.0)
        self.assertEqual(ORB_FLY_DURATION, 0.4)
        self.assertEqual(STATUS_BAR_HEIGHT, 1)


class TestStatusBarHeadless(unittest.IsolatedAsyncioTestCase):
    def _submit_now(self, app: JarvisApp, text: str) -> None:
        from textual.widgets import Input

        input_widget = app.screen.query_one("#command-input", Input)
        input_widget.value = text
        input_widget.focus()
        app.screen.on_input_submitted(Input.Submitted(input_widget, text))

    async def test_bar_clock_same_frame_title_waits_for_orb_40_and_56(self):
        for cols in (40, 56):
            with self.subTest(cols=cols):
                app = JarvisApp(platform=FakePlatform())
                with patch(
                    "jarvis_foss.tui.screens.ORB_PLAY_DURATION", 0.25
                ), patch("jarvis_foss.tui.screens.ORB_FLY_DURATION", 0.12):
                    async with app.run_test(size=(cols, 20)) as pilot:
                        await pilot.pause()
                        screen = app.screen
                        bar = screen.query_one("#status-bar", StatusBar)
                        self.assertTrue(screen.has_class("home"))
                        self.assertFalse(bar.display)

                        self._submit_now(app, "battery")
                        # Same frame as the banner disappears: bar is shown,
                        # the clock is readable and the wordmark is hidden.
                        self.assertFalse(screen.has_class("home"))
                        self.assertTrue(bar.display)
                        self.assertEqual(bar.reveal, "hidden")
                        self.assertRegex(bar.clock_text, r"^\d{2}\.\d{2}$")
                        await pilot.pause()
                        self.assertEqual(bar.region.height, STATUS_BAR_HEIGHT)
                        self.assertEqual(
                            screen.query_one("#output").region.y, 1
                        )
                        strips = screen._compositor.render_strips(screen.size)
                        self.assertRegex(
                            strips[0].text, r"\d{2}\.\d{2}"
                        )
                        self.assertNotIn(STATUS_TITLE, strips[0].text)
                        self.assertTrue(
                            screen.query_one("#orb").display
                        )

                        await wait_until(
                            lambda: bar.reveal == "full"
                            and not screen.query_one("#orb").display
                        )
                        await pilot.pause()
                        strips = screen._compositor.render_strips(screen.size)
                        self.assertEqual(bar.region.height, 1)
                        self.assertRegex(strips[0].text, r"\d{2}\.\d{2}")
                        self.assertIn(STATUS_TITLE, strips[0].text)
                        plain = bar.render().plain
                        self.assertEqual(len(plain.splitlines()), 1)
                        self.assertNotIn("CPU", plain)
                        self.assertNotIn("RAM", plain)
                        # Clock starts one padding column after the accent.
                        bar_left = bar.region.x
                        text_start = bar.content_region.x
                        self.assertGreaterEqual(text_start, bar_left + 2)
                        self.assertEqual(
                            strips[0].text.index(bar.clock_text),
                            text_start,
                        )
                        for line in strips:
                            self.assertNotIn("CPU", line.text)
                            self.assertNotIn("RAM", line.text)
                            self.assertLessEqual(len(line.text), cols)

    async def test_home_still_hides_bar_and_clock_during_clear(self):
        app = JarvisApp(platform=FakePlatform())
        with patch("jarvis_foss.tui.screens.ORB_PLAY_DURATION", 0.2), patch(
            "jarvis_foss.tui.screens.ORB_FLY_DURATION", 0.1
        ):
            async with app.run_test(size=(40, 20)) as pilot:
                await pilot.pause()
                screen = app.screen
                bar = screen.query_one("#status-bar", StatusBar)
                self._submit_now(app, "battery")
                await pilot.pause()
                self.assertTrue(bar.display)
                self._submit_now(app, "/clear")
                self.assertTrue(screen.has_class("home"))
                self.assertFalse(bar.display)
                self.assertEqual(bar.reveal, "hidden")
                self.assertRegex(bar.clock_text, r"^\d{2}\.\d{2}$")


if __name__ == "__main__":
    unittest.main()
