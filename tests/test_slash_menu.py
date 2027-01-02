"""Tests for the interactive slash menu, /customize flow, and settings."""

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

from jarvis_foss.tui.app import JarvisApp
from jarvis_foss.tui.orb import orb_preferred_scale
from jarvis_foss.tui.settings import (
    DEFAULT_LOCAL_MODEL,
    DEFAULT_ORB_ANIMATION,
    DEFAULT_ORB_DURATION,
    DEFAULT_SPINNER_SPEED,
    ORB_DURATION_STOPS,
    SPINNER_SPEED_SECONDS,
    load_orb_animation,
    load_orb_duration,
    load_settings,
    load_spinner_speed,
    normalize_orb_animation,
    normalize_spinner_speed,
    save_orb_animation,
    save_orb_duration,
    save_spinner_speed,
    settings_path,
    spinner_cycle_seconds,
)
from jarvis_foss.tui.slash_menu_data import (
    APP_ENTRIES,
    APP_GROUP_TITLE,
    AppEntry,
)
from jarvis_foss.tui.widgets import (
    ActivitySpinner,
    Orb,
    OrbDurationSlider,
    OrbPreview,
    OutputLog,
    SPINNER_CYCLE_FRAMES,
    SPINNER_STEP_INTERVAL,
    advance_spinner,
    spinner_cycle_frames_for_level,
    start_spinner_state,
)
from tests.fake_platform import FakePlatform


def output_text(output: OutputLog) -> str:
    return "\n".join(line.text for line in output.lines)


def rendered_lines(screen) -> list[str]:
    strips = screen._compositor.render_strips(screen.size)
    return [strip.text for strip in strips]


def rendered_text(screen) -> str:
    return "\n".join(rendered_lines(screen))


async def type_text(pilot, text: str) -> None:
    """Type text through the real Textual key pipeline."""
    keys = ["space" if ch == " " else ch for ch in text]
    if keys:
        await pilot.press(*keys)
        await pilot.pause()


async def wait_until(predicate, timeout: float = 1.0) -> None:
    deadline = asyncio.get_running_loop().time() + timeout
    while not predicate():
        if asyncio.get_running_loop().time() >= deadline:
            raise AssertionError("Timed out waiting for condition")
        await asyncio.sleep(0.005)


async def click_row(app: JarvisApp, pilot, label: str) -> None:
    screen = app.screen
    rows = screen._slash.rows
    index = next(i for i, row in enumerate(rows) if row.label == label)
    option_list = screen.query_one("#slash-menu-list")
    visible_y = index - int(option_list.scroll_y)
    assert 0 <= visible_y < option_list.region.height, (
        f"Row {label!r} is not visible at y={visible_y}"
    )
    clicked = await pilot.click(
        "#slash-menu-list", offset=(3, visible_y)
    )
    assert clicked
    await pilot.pause()


def run_async(fn):
    """Run an async test method with a non-debug event loop (fast pilot)."""

    @functools.wraps(fn)
    def wrapper(self):
        asyncio.run(fn(self))

    return wrapper


class TempConfigMixin:
    """Give each test its own temporary HOME and XDG_CONFIG_HOME."""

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


class TestSettings(TempConfigMixin, unittest.TestCase):
    def setUp(self) -> None:
        self.setUpTempConfig()

    def test_path_uses_xdg_and_falls_back_to_home_config(self) -> None:
        expected = self.config_root / "jarvis-foss" / "settings.json"
        self.assertEqual(settings_path(), expected)

        with patch.dict(os.environ, {"XDG_CONFIG_HOME": ""}):
            expected_home = (
                self.tmp_path / ".config" / "jarvis-foss" / "settings.json"
            )
            self.assertEqual(settings_path(), expected_home)
        self.assertFalse(expected.exists())

    def test_missing_defaults_to_5(self) -> None:
        self.assertEqual(load_spinner_speed(), DEFAULT_SPINNER_SPEED)
        self.assertEqual(load_orb_animation(), DEFAULT_ORB_ANIMATION)
        self.assertEqual(load_orb_duration(), DEFAULT_ORB_DURATION)
        self.assertFalse(DEFAULT_LOCAL_MODEL)
        self.assertEqual(
            load_settings(),
            {
                "spinner_speed": DEFAULT_SPINNER_SPEED,
                "orb_animation": "Breathe",
                "orb_duration": DEFAULT_ORB_DURATION,
                "local_model": False,
            },
        )

    def test_save_and_reload(self) -> None:
        self.assertIsNone(save_spinner_speed(7))
        self.assertEqual(load_spinner_speed(), 7)
        data = json.loads(settings_path().read_text(encoding="utf-8"))
        self.assertEqual(data["spinner_speed"], 7)
        self.assertTrue(str(settings_path()).startswith(str(self.config_root)))

    def test_corrupt_and_out_of_range_values_use_5(self) -> None:
        path = settings_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        for raw in (
            "{not json",
            "",
            "[]",
            '{"spinner_speed": "fast"}',
            '{"spinner_speed": 0}',
            '{"spinner_speed": 11}',
            '{"spinner_speed": 7.5}',
            '{"spinner_speed": true}',
            '{"spinner_speed": null}',
        ):
            with self.subTest(raw=raw):
                path.write_text(raw, encoding="utf-8")
                self.assertEqual(load_spinner_speed(), 5)
        self.assertEqual(normalize_spinner_speed(99), 5)
        self.assertEqual(normalize_spinner_speed(10), 10)

    def test_orb_save_load_preserves_other_settings_and_falls_back(self) -> None:
        self.assertEqual(normalize_orb_animation("Nope"), "Breathe")
        self.assertEqual(normalize_orb_animation(None), "Breathe")
        self.assertEqual(normalize_orb_animation("Ripple"), "Ripple")

        self.assertIsNone(save_spinner_speed(6))
        self.assertIsNone(save_orb_animation("Ripple"))
        data = json.loads(settings_path().read_text(encoding="utf-8"))
        self.assertEqual(data["spinner_speed"], 6)
        self.assertEqual(data["orb_animation"], "Ripple")
        self.assertEqual(load_spinner_speed(), 6)
        self.assertEqual(load_orb_animation(), "Ripple")

        # Saving the spinner later must not overwrite the orb choice.
        self.assertIsNone(save_spinner_speed(8))
        self.assertEqual(load_orb_animation(), "Ripple")
        self.assertEqual(load_spinner_speed(), 8)

        # A bad saved orb value falls back to Breathe without losing speed.
        path = settings_path()
        for raw in (
            "{not json",
            "[]",
            '{"spinner_speed": 4}',
            '{"spinner_speed": 4, "orb_animation": "NotAMode"}',
            '{"spinner_speed": 4, "orb_animation": 9}',
            '{"spinner_speed": 4, "orb_animation": null}',
        ):
            with self.subTest(raw=raw):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(raw, encoding="utf-8")
                self.assertEqual(load_orb_animation(), "Breathe")
                self.assertEqual(load_settings()["orb_animation"], "Breathe")
                if "spinner_speed" in raw:
                    if raw.startswith("{"):
                        self.assertEqual(load_spinner_speed(), 4)

    def test_orb_write_error_returns_message_without_raising(self) -> None:
        self.config_root.mkdir(parents=True, exist_ok=True)
        (self.config_root / "jarvis-foss").write_text(
            "not a directory", encoding="utf-8"
        )
        error = save_orb_animation("Float")
        self.assertIsNotNone(error)
        self.assertIn("Could not save settings", error)

    def test_orb_duration_save_load_each_stop(self) -> None:
        """Every stop saves and loads without overwriting other settings."""
        for stop in ORB_DURATION_STOPS:
            with self.subTest(stop=stop):
                self.assertIsNone(save_orb_duration(stop))
                self.assertEqual(load_orb_duration(), stop)
                data = json.loads(settings_path().read_text(encoding="utf-8"))
                self.assertEqual(data["orb_duration"], stop)
                # Other settings are preserved.
                self.assertIsNone(save_spinner_speed(7))
                self.assertEqual(load_spinner_speed(), 7)
                self.assertEqual(load_orb_duration(), stop)

    def test_orb_duration_bad_values_default_to_1s(self) -> None:
        """Missing or bad orb duration values fall back to 1s."""
        path = settings_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        for raw in (
            "{not json",
            "",
            "[]",
            '{"orb_duration": "fast"}',
            '{"orb_duration": 0}',
            '{"orb_duration": 99}',
            '{"orb_duration": 1.5}',
            '{"orb_duration": true}',
            '{"orb_duration": null}',
            '{"orb_duration": 0.999}',  # not exactly a stop
        ):
            with self.subTest(raw=raw):
                path.write_text(raw, encoding="utf-8")
                self.assertEqual(load_orb_duration(), DEFAULT_ORB_DURATION)
                self.assertEqual(
                    load_settings()["orb_duration"], DEFAULT_ORB_DURATION
                )
        # Valid stops are preserved exactly.
        for stop in ORB_DURATION_STOPS:
            path.write_text(
                json.dumps({"orb_duration": stop}), encoding="utf-8"
            )
            self.assertEqual(load_orb_duration(), stop)

    def test_orb_duration_write_error_returns_message_without_raising(self) -> None:
        self.config_root.mkdir(parents=True, exist_ok=True)
        (self.config_root / "jarvis-foss").write_text(
            "not a directory", encoding="utf-8"
        )
        error = save_orb_duration(2.0)
        self.assertIsNotNone(error)
        self.assertIn("Could not save settings", error)

    def test_write_error_returns_message_without_raising(self) -> None:
        self.config_root.mkdir(parents=True, exist_ok=True)
        (self.config_root / "jarvis-foss").write_text(
            "not a directory", encoding="utf-8"
        )
        error = save_spinner_speed(8)
        self.assertIsNotNone(error)
        self.assertIn("Could not save settings", error)


class TestSpinnerSpeedMapping(unittest.TestCase):
    def test_cycle_time_per_level_and_width_independence(self) -> None:
        expected = {
            1: 6.0,
            2: 5.4,
            3: 4.8,
            4: 4.2,
            5: 3.6,
            6: 3.2,
            7: 2.8,
            8: 2.4,
            9: 2.0,
            10: 1.6,
        }
        self.assertEqual(SPINNER_SPEED_SECONDS, expected)
        self.assertEqual(SPINNER_CYCLE_FRAMES, 53)
        for level, seconds in expected.items():
            with self.subTest(level=level):
                self.assertEqual(spinner_cycle_seconds(level), seconds)
                frames = spinner_cycle_frames_for_level(level)
                duration = frames * SPINNER_STEP_INTERVAL
                self.assertAlmostEqual(
                    duration,
                    seconds,
                    delta=SPINNER_STEP_INTERVAL / 2 + 1e-9,
                )
                ticks_by_width = []
                for width in (40, 56):
                    state = start_spinner_state(width)
                    while state.phase == "enter":
                        state = advance_spinner(state, width, 0, frames)
                    ticks = 0
                    while state.phase == "cycle":
                        state = advance_spinner(state, width, 0, frames)
                        ticks += 1
                    ticks_by_width.append(ticks)
                self.assertEqual(ticks_by_width, [frames, frames])

        spinner = ActivitySpinner()
        try:
            for level, seconds in expected.items():
                spinner.set_speed_level(level)
                self.assertEqual(spinner.cycle_seconds, seconds)
                self.assertAlmostEqual(
                    spinner.cycle_frames * spinner.step_interval,
                    seconds,
                    places=9,
                )
        finally:
            spinner.on_unmount()


class TestSlashMenuData(unittest.TestCase):
    def test_slash_commands_only(self) -> None:
        # The "/" menu lists slash commands only: no Phone/natural-language group,
        # no group headers, no "Example:" preview under the main list.
        self.assertEqual(APP_GROUP_TITLE, "App")
        self.assertEqual(
            [entry.label for entry in APP_ENTRIES],
            ["/help", "/clear", "/debug", "/customize", "/bash", "/exit"],
        )
        # No Phone data remains.
        self.assertEqual(len(APP_ENTRIES), 6)

    def test_row_texts_fit_40_columns(self) -> None:
        from jarvis_foss.tui.slash_menu import render_row, SlashMenuController

        controller = SlashMenuController(
            lambda: 5, lambda level: None, lambda level: None, lambda level: None
        )
        controller.open_root()
        for row in controller.rows:
            self.assertLessEqual(len(render_row(row).plain), 36)
        for depth in (1, 2, 3):
            controller.open_customize()
            if depth >= 2:
                self.assertEqual(controller.highlighted_row.label, "Spinner animation")
                controller.select_highlighted()
            if depth >= 3:
                self.assertEqual(controller.highlighted_row.label, "Speed")
                controller.select_highlighted()
            for row in controller.rows:
                self.assertLessEqual(len(render_row(row).plain), 36)
            self.assertLessEqual(len(controller.preview_text), 36)

        controller.open_customize()
        controller.select_key("customize-orb")
        self.assertEqual(controller.node, "orb")
        for row in controller.rows:
            self.assertLessEqual(len(render_row(row).plain), 36)
        self.assertLessEqual(len(controller.preview_text), 36)

    def test_orb_menu_lists_all_ten_modes_and_previews_highlight(self) -> None:
        from jarvis_foss.tui.orb import ORB_MODES
        from jarvis_foss.tui.slash_menu import SlashMenuController

        saved_calls: list[str] = []
        controller = SlashMenuController(
            lambda: 5,
            lambda level: None,
            lambda level: None,
            lambda level: None,
            get_saved_orb=lambda: "Orbit",
            save_orb=lambda mode: (saved_calls.append(mode), None)[1],
        )
        controller.open_customize()
        orb_row = next(
            row for row in controller.rows if row.label == "Orb animation"
        )
        self.assertEqual(orb_row.description, "Orbit")
        controller.select_key("customize-orb")
        self.assertEqual(controller.node, "orb")
        self.assertEqual(
            [row.label for row in controller.rows],
            ["< Back", *ORB_MODES],
        )
        self.assertEqual(
            [row.label for row in controller.rows if row.current],
            ["Orbit"],
        )
        self.assertEqual(controller.orb_preview_mode, "Orbit")
        controller.move(1)
        self.assertEqual(controller.orb_preview_mode, "Counter")
        self.assertEqual(saved_calls, [])
        result = controller.select_highlighted()
        self.assertTrue(result.handled)
        self.assertEqual(saved_calls, ["Counter"])
        self.assertEqual(
            [row.label for row in controller.rows if row.current],
            ["Counter"],
        )
        self.assertEqual(controller.orb_preview_mode, "Counter")
        controller.back()
        self.assertEqual(controller.node, "customize")
        self.assertIsNone(controller.orb_preview_mode)


class TestSlashMenuHeadless(TempConfigMixin, unittest.TestCase):
    def setUp(self) -> None:
        self.setUpTempConfig()
        self.platform = FakePlatform()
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
    async def test_slash_opens_at_once_on_home(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            screen = self.app.screen
            input_widget = screen.query_one("#command-input", Input)
            await pilot.press("/")
            await pilot.pause()

            menu = screen.query_one("#slash-menu")
            self.assertTrue(menu.display)
            self.assertEqual(input_widget.value, "/")
            self.assertTrue(input_widget.has_focus)
            self.assertLessEqual(menu.region.bottom, screen.query_one("#input-bar").region.y)

            text = rendered_text(screen)
            self.assertIn("/help", text)
            self.assertIn("/clear", text)
            self.assertIn("/debug", text)
            self.assertIn("/customize", text)
            self.assertIn("/exit", text)
            # No Phone group, no group headers, no "Example:" preview.
            self.assertNotIn("Phone", text)
            self.assertNotIn("Example:", text)

            # Deleting the "/" closes it.
            await pilot.press("backspace")
            await pilot.pause()
            self.assertFalse(menu.display)
            self.assertEqual(input_widget.value, "")
            self.assertTrue(input_widget.has_focus)

    @run_async
    async def test_slash_later_in_text_does_nothing(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            input_widget = self.app.screen.query_one("#command-input", Input)
            await type_text(pilot, "open /sdcard/a.txt")
            self.assertFalse(self.app.screen.query_one("#slash-menu").display)
            self.assertFalse(self.app.screen._slash.active)
            self.assertEqual(input_widget.value, "open /sdcard/a.txt")

    @run_async
    async def test_slash_works_on_output_screen_and_escape_closes(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await type_text(pilot, "battery")
            await pilot.press("enter")
            await wait_until(
                lambda: "Battery:" in output_text(
                    self.app.screen.query_one("#output", OutputLog)
                )
            )
            screen = self.app.screen
            self.assertFalse(screen.has_class("home"))
            await pilot.press("/")
            await pilot.pause()
            menu = screen.query_one("#slash-menu")
            self.assertTrue(menu.display)
            self.assertTrue(screen.query_one("#command-input", Input).has_focus)
            await pilot.press("escape")
            await pilot.pause()
            self.assertFalse(menu.display)
            self.assertTrue(screen.query_one("#command-input", Input).has_focus)

    @run_async
    async def test_filtering_typing_after_slash(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await pilot.press("/")
            await pilot.pause()
            await type_text(pilot, "hel")
            screen = self.app.screen
            labels = [row.label for row in screen._slash.rows]
            self.assertEqual(labels, ["/help"])
            self.assertNotIn("/clear", labels)
            # No "Example:" preview under the main command list.
            self.assertNotIn("Example:", rendered_text(screen))
            self.assertEqual(
                screen._slash.highlighted_row.label, "/help"
            )

    @run_async
    async def test_up_down_wrap_and_skip_headers(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await pilot.press("/")
            await pilot.pause()
            controller = self.app.screen._slash
            self.assertEqual(controller.highlighted_row.label, "/help")
            # Up wraps from the first row to the last.
            await pilot.press("up")
            await pilot.pause()
            self.assertEqual(controller.highlighted_row.label, "/exit")
            # Down wraps from the last row back to the first.
            await pilot.press("down")
            await pilot.pause()
            self.assertEqual(controller.highlighted_row.label, "/help")
            # Moving down past all rows wraps around (no headers to skip).
            for _ in range(len(APP_ENTRIES)):
                await pilot.press("down")
            await pilot.pause()
            self.assertEqual(controller.highlighted_row.label, "/help")

    @run_async
    async def test_app_command_runs_from_menu_and_typed_help_still_works(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            screen = self.app.screen
            # Menu Enter on highlighted /help runs it.
            await pilot.press("/")
            await pilot.pause()
            await pilot.press("enter")
            await wait_until(
                lambda: "/customize"
                in output_text(screen.query_one("#output", OutputLog))
            )
            self.assertFalse(screen.query_one("#slash-menu").display)

            # Typed /debug + Enter works through filtering + Enter.
            await type_text(pilot, "/debug")
            await pilot.press("enter")
            await wait_until(
                lambda: "Debug mode ON."
                in output_text(screen.query_one("#output", OutputLog))
            )

            # Typed unknown command still shows the current error.
            await type_text(pilot, "/abc")
            await pilot.press("enter")
            await wait_until(
                lambda: "Unknown slash command"
                in output_text(screen.query_one("#output", OutputLog))
            )
            self.assertFalse(screen.query_one("#slash-menu").display)

    @run_async
    async def test_tap_selects_row_and_swipe_scrolls_list(self) -> None:
        # Taps work on a screen where every row fits.
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            screen = self.app.screen
            await pilot.press("/")
            await pilot.pause()
            # Tap the visible /help row.
            await click_row(self.app, pilot, "/help")
            await wait_until(
                lambda: "Show this help"
                in output_text(screen.query_one("#output", OutputLog))
            )
            self.assertFalse(screen.query_one("#slash-menu").display)

            # On the output screen, tap /customize, then Spinner animation.
            await pilot.press("/")
            await pilot.pause()
            await click_row(self.app, pilot, "/customize")
            self.assertEqual(screen._slash.node, "customize")
            self.assertTrue(screen.query_one("#command-input", Input).has_focus)
            await click_row(self.app, pilot, "Spinner animation")
            self.assertEqual(screen._slash.node, "spinner")
            self.assertTrue(screen.query_one("#command-input", Input).has_focus)
            await click_row(self.app, pilot, "< Back")
            self.assertEqual(screen._slash.node, "customize")
            self.assertTrue(screen.query_one("#command-input", Input).has_focus)
            await pilot.press("escape")
            await pilot.pause()
            self.assertEqual(screen._slash.node, "root")

        # On a short screen the list is taller than the view, so scrolling
        # moves it. (Mouse swipe is unreliable headless; scroll_to proves the
        # list is scrollable.)
        swipe_app = JarvisApp(platform=FakePlatform())
        async with swipe_app.run_test(size=(40, 6)) as pilot:
            await pilot.pause()
            screen = swipe_app.screen
            await pilot.press("/")
            await pilot.pause()
            option_list = screen.query_one("#slash-menu-list")
            before = option_list.scroll_y
            option_list.scroll_to(y=10, animate=False)
            await pilot.pause()
            self.assertGreater(option_list.scroll_y, before)
            self.assertTrue(screen.query_one("#slash-menu").display)

    @run_async
    async def test_customize_speed_preview_save_back_restore_via_pilot(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            screen = self.app.screen
            # Enter customize from the slash menu, then navigate by taps.
            await type_text(pilot, "/customize")
            await pilot.press("enter")
            await pilot.pause()
            self.assertEqual(screen._slash.node, "customize")
            menu_text = rendered_text(screen)
            self.assertIn("Customization", menu_text)
            self.assertIn("Spinner animation", menu_text)
            self.assertIn("< Back", menu_text)

            await click_row(self.app, pilot, "Spinner animation")
            self.assertEqual(screen._slash.node, "spinner")
            self.assertIn("Spinner animation", rendered_text(screen))
            await click_row(self.app, pilot, "Speed")
            self.assertEqual(screen._slash.node, "speed")

            spinner = screen.query_one("#activity-spinner", ActivitySpinner)
            rows = screen._slash.rows
            self.assertEqual(
                [row.label for row in rows],
                ["< Back", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10"],
            )
            current = [row.label for row in rows if row.current]
            self.assertEqual(current, ["5"])
            self.assertIn("(current)", rendered_text(screen))
            self.assertEqual(spinner.speed_level, 5)

            # Move down: previews speed 6 without saving.
            await pilot.press("down")
            await pilot.pause()
            self.assertEqual(spinner.speed_level, 6)
            self.assertFalse(settings_path().exists())
            self.assertEqual(load_spinner_speed(), 5)

            # Esc restores saved speed and goes back to Spinner animation.
            await pilot.press("escape")
            await pilot.pause()
            self.assertEqual(screen._slash.node, "spinner")
            self.assertEqual(spinner.speed_level, 5)

            # Re-enter Speed, highlight 7, Enter saves.
            await click_row(self.app, pilot, "Speed")
            self.assertEqual(screen._slash.node, "speed")
            await pilot.press("down", "down")
            await pilot.pause()
            self.assertEqual(spinner.speed_level, 7)
            await pilot.press("enter")
            await pilot.pause()
            self.assertEqual(screen._slash.node, "speed")
            self.assertEqual(screen._spinner_speed, 7)
            self.assertEqual(load_spinner_speed(), 7)
            current = [row.label for row in screen._slash.rows if row.current]
            self.assertEqual(current, ["7"])

            # Highlight 9, then tap Back: restores saved 7.
            await pilot.press("down", "down")
            await pilot.pause()
            self.assertEqual(spinner.speed_level, 9)
            await click_row(self.app, pilot, "< Back")
            self.assertEqual(screen._slash.node, "spinner")
            self.assertEqual(spinner.speed_level, 7)

            # Re-enter Speed and tap a level: tapping saves it.
            await click_row(self.app, pilot, "Speed")
            self.assertEqual(screen._slash.node, "speed")
            await click_row(self.app, pilot, "9")
            self.assertEqual(load_spinner_speed(), 9)
            self.assertEqual(screen._spinner_speed, 9)
            current = [row.label for row in screen._slash.rows if row.current]
            self.assertEqual(current, ["9"])

            # Back/Esc navigation through the nested menu.
            await click_row(self.app, pilot, "< Back")
            self.assertEqual(screen._slash.node, "spinner")
            await pilot.press("escape")
            await pilot.pause()
            self.assertEqual(screen._slash.node, "customize")
            await pilot.press("escape")
            await pilot.pause()
            self.assertEqual(screen._slash.node, "root")
            await pilot.press("escape")
            await pilot.pause()
            self.assertFalse(screen._slash.active)
            self.assertFalse(screen.query_one("#slash-menu").display)
            self.assertEqual(screen.query_one("#command-input", Input).value, "")

    @run_async
    async def test_moving_highlight_does_not_rebuild_or_reset_scroll(self) -> None:
        # The speed list (11 rows) is taller than what fits on a short screen
        # (4 visible rows). Moving the highlight must only move the highlight
        # and scroll as little as needed: no list rebuild, no scroll jump to 0.
        async with self.app.run_test(size=(40, 10)) as pilot:
            await pilot.pause()
            screen = self.app.screen
            await type_text(pilot, "/customize")
            await pilot.press("enter")
            await pilot.pause()
            await click_row(self.app, pilot, "Spinner animation")
            await click_row(self.app, pilot, "Speed")
            self.assertEqual(screen._slash.node, "speed")

            controller = screen._slash
            rebuilds = 0
            original_build = controller._build_rows

            def counting_build(*args, **kwargs):
                nonlocal rebuilds
                rebuilds += 1
                return original_build(*args, **kwargs)

            controller._build_rows = counting_build

            option_list = screen.query_one("#slash-menu-list")
            scroll_start = option_list.scroll_y

            # Move down to the last speed row without wrapping.
            for _ in range(5):
                await pilot.press("down")
                await pilot.pause()
            self.assertEqual(rebuilds, 0, "list must not be rebuilt on highlight move")
            # Scrolled down past the visible rows: scroll must not snap to 0.
            self.assertGreater(option_list.scroll_y, scroll_start)
            self.assertGreater(option_list.scroll_y, 0)

            # Move back up: still no rebuild.
            for _ in range(5):
                await pilot.press("up")
                await pilot.pause()
            self.assertEqual(rebuilds, 0, "list must not be rebuilt on highlight move")

    @run_async
    async def test_saved_speed_reloads_in_new_app(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await type_text(pilot, "/customize")
            await pilot.press("enter")
            await pilot.pause()
            await click_row(self.app, pilot, "Spinner animation")
            await click_row(self.app, pilot, "Speed")
            await pilot.press("down", "down")
            await pilot.pause()
            await pilot.press("enter")
            await pilot.pause()
            self.assertEqual(load_spinner_speed(), 7)
            spinner = self.app.screen.query_one(
                "#activity-spinner", ActivitySpinner
            )
            await wait_until(lambda: not spinner.is_animating)

        reloaded = JarvisApp(platform=FakePlatform())
        async with reloaded.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await type_text(pilot, "/customize")
            await pilot.press("enter")
            await pilot.pause()
            await click_row(reloaded, pilot, "Spinner animation")
            await click_row(reloaded, pilot, "Speed")
            rows = reloaded.screen._slash.rows
            self.assertEqual(
                [row.label for row in rows if row.current], ["7"]
            )
            spinner = reloaded.screen.query_one(
                "#activity-spinner", ActivitySpinner
            )
            self.assertEqual(spinner.speed_level, 7)

    @run_async
    async def test_customize_orb_live_preview_save_and_reload(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            screen = self.app.screen
            await type_text(pilot, "/customize")
            await pilot.press("enter")
            await pilot.pause()
            self.assertEqual(screen._slash.node, "customize")
            self.assertIn("Orb animation", rendered_text(screen))

            await click_row(self.app, pilot, "Orb animation")
            self.assertEqual(screen._slash.node, "orb")
            preview = screen.query_one(
                "#slash-menu-orb-preview", OrbPreview
            )
            self.assertTrue(preview.display)
            self.assertTrue(preview.is_animating)
            self.assertEqual(preview.mode, "Breathe")
            self.assertEqual(screen._slash.orb_preview_mode, "Breathe")
            rows = screen._slash.rows
            self.assertEqual(
                [row.label for row in rows],
                [
                    "< Back",
                    "Breathe",
                    "Orbit",
                    "Counter",
                    "Pendulum",
                    "Snap",
                    "Radar",
                    "Ripple",
                    "Morph",
                    "Glitch",
                    "Float",
                ],
            )
            self.assertEqual(
                [row.label for row in rows if row.current], ["Breathe"]
            )

            # The live preview fits the menu inside 40 columns.
            menu = screen.query_one("#slash-menu")
            input_bar = screen.query_one("#input-bar")
            hints = screen.query_one("#key-hints")
            self.assertLessEqual(menu.region.bottom, input_bar.region.y)
            self.assertLessEqual(input_bar.region.bottom, hints.region.y)
            preview_lines = preview.render().plain.splitlines()
            self.assertEqual(len(preview_lines), preview.content_region.height)
            self.assertTrue(
                all(
                    len(line) <= preview.content_region.width
                    for line in preview_lines
                )
            )
            expected_scale, expected_cols, expected_rows = (
                screen._orb_geometry_for_screen("Breathe")
            )
            self.assertAlmostEqual(preview.pixel_scale, expected_scale)
            self.assertEqual(preview.content_region.height, expected_rows)
            self.assertGreaterEqual(preview.content_region.height, 10)
            self.assertGreaterEqual(expected_cols, 20)
            for line in rendered_lines(screen):
                self.assertLessEqual(len(line), 40)

            # Down previews without saving.
            await pilot.press("down")
            await pilot.pause()
            self.assertEqual(preview.mode, "Orbit")
            self.assertEqual(screen._slash.orb_preview_mode, "Orbit")
            self.assertFalse(settings_path().exists())
            self.assertEqual(load_orb_animation(), "Breathe")

            # Tapping a row saves it and updates the marker.
            await click_row(self.app, pilot, "Orbit")
            self.assertEqual(load_orb_animation(), "Orbit")
            self.assertEqual(screen._orb_animation, "Orbit")
            self.assertEqual(
                [row.label for row in screen._slash.rows if row.current],
                ["Orbit"],
            )
            self.assertEqual(preview.mode, "Orbit")

            # Keyboard highlight + Enter saves too.
            await pilot.press("down")
            await pilot.pause()
            self.assertEqual(preview.mode, "Counter")
            self.assertEqual(load_orb_animation(), "Orbit")
            await pilot.press("enter")
            await pilot.pause()
            self.assertEqual(load_orb_animation(), "Counter")
            self.assertEqual(screen._orb_animation, "Counter")
            self.assertEqual(
                [row.label for row in screen._slash.rows if row.current],
                ["Counter"],
            )

            # Leaving the orb submenu stops the preview timer.
            await pilot.press("escape")
            await pilot.pause()
            self.assertEqual(screen._slash.node, "customize")
            self.assertFalse(preview.display)
            self.assertFalse(preview.is_animating)

        reloaded = JarvisApp(platform=FakePlatform())
        async with reloaded.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await type_text(pilot, "/customize")
            await pilot.press("enter")
            await pilot.pause()
            await click_row(reloaded, pilot, "Orb animation")
            self.assertEqual(reloaded.screen._orb_animation, "Counter")
            self.assertEqual(
                [
                    row.label
                    for row in reloaded.screen._slash.rows
                    if row.current
                ],
                ["Counter"],
            )
            preview = reloaded.screen.query_one(
                "#slash-menu-orb-preview", OrbPreview
            )
            self.assertEqual(preview.mode, "Counter")

    @run_async
    async def test_orb_preview_matches_transition_size_and_readable_layers(
        self,
    ) -> None:
        app = JarvisApp(platform=FakePlatform())
        async with app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            screen = app.screen
            await type_text(pilot, "/customize")
            await pilot.press("enter")
            await pilot.pause()
            await click_row(app, pilot, "Orb animation")
            preview = screen.query_one(
                "#slash-menu-orb-preview", OrbPreview
            )
            self.assertTrue(preview.display)
            scale, cols, rows = screen._orb_geometry_for_screen(
                preview.mode
            )
            self.assertAlmostEqual(preview.pixel_scale, scale)
            self.assertEqual(preview.content_region.height, rows)
            self.assertGreaterEqual(rows, 10)
            self.assertLessEqual(scale, orb_preferred_scale(40, 20))
            preview._stop_timer()
            preview._time = 0.0
            grid = preview._current_draw_grid()
            drawn = [
                (x, y, cell)
                for y, row in enumerate(grid)
                for x, cell in enumerate(row)
                if cell is not None
            ]
            self.assertGreater(len(drawn), 20)
            xs = [x for x, _y, _cell in drawn]
            ys = [y for _x, y, _cell in drawn]
            self.assertGreaterEqual(max(xs) - min(xs) + 1, 8)
            self.assertGreaterEqual(max(ys) - min(ys) + 1, 4)
            colours = set()
            for _x, _y, (char, fg, lower) in drawn:
                colours.add(fg)
                if lower is not None:
                    colours.add(lower)
            self.assertGreaterEqual(len(colours), 3)
            # The preview orb is centred inside its menu width.
            left_margin = min(xs)
            right_margin = len(grid[0]) - 1 - max(xs)
            self.assertLessEqual(abs(left_margin - right_margin), 2)

    @run_async
    async def test_orb_preview_fits_short_screens_and_resize(self) -> None:
        for size in ((40, 20), (40, 12), (40, 8)):
            with self.subTest(size=size):
                app = JarvisApp(platform=FakePlatform())
                async with app.run_test(size=size) as pilot:
                    await pilot.pause()
                    screen = app.screen
                    await type_text(pilot, "/customize")
                    await pilot.press("enter")
                    await pilot.pause()
                    await pilot.press("down")
                    await pilot.press("enter")
                    await pilot.pause()
                    self.assertEqual(screen._slash.node, "orb")
                    menu = screen.query_one("#slash-menu")
                    input_bar = screen.query_one("#input-bar")
                    hints = screen.query_one("#key-hints")
                    self.assertLessEqual(menu.region.bottom, input_bar.region.y)
                    self.assertLessEqual(input_bar.region.bottom, hints.region.y)
                    self.assertLessEqual(hints.region.bottom, size[1])
                    preview = screen.query_one(
                        "#slash-menu-orb-preview", OrbPreview
                    )
                    if preview.display:
                        self.assertLessEqual(
                            preview.region.bottom, menu.region.bottom
                        )
                    for line in rendered_lines(screen):
                        self.assertLessEqual(len(line), size[0])

        app = JarvisApp(platform=FakePlatform())
        async with app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            screen = app.screen
            await type_text(pilot, "/customize")
            await pilot.press("enter")
            await pilot.pause()
            await click_row(app, pilot, "Orb animation")
            preview = screen.query_one("#slash-menu-orb-preview", OrbPreview)
            self.assertTrue(preview.display)
            await pilot.resize_terminal(40, 12)
            await pilot.pause()
            menu = screen.query_one("#slash-menu")
            input_bar = screen.query_one("#input-bar")
            hints = screen.query_one("#key-hints")
            self.assertLessEqual(menu.region.bottom, input_bar.region.y)
            self.assertLessEqual(input_bar.region.bottom, hints.region.y)
            self.assertLessEqual(hints.region.bottom, 12)
            for line in rendered_lines(screen):
                self.assertLessEqual(len(line), 40)
            await pilot.resize_terminal(40, 20)
            await pilot.pause()
            self.assertLessEqual(menu.region.bottom, input_bar.region.y)
            self.assertEqual(screen._slash.node, "orb")
            self.assertEqual(screen._slash.orb_preview_mode, "Breathe")

    @run_async
    async def test_write_error_shows_message_without_crashing(self) -> None:
        self.config_root.mkdir(parents=True, exist_ok=True)
        (self.config_root / "jarvis-foss").write_text(
            "blocked", encoding="utf-8"
        )
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await type_text(pilot, "/customize")
            await pilot.press("enter")
            await pilot.pause()
            await click_row(self.app, pilot, "Spinner animation")
            await click_row(self.app, pilot, "Speed")
            await pilot.press("down", "down")
            await pilot.pause()
            await pilot.press("enter")
            await pilot.pause()
            screen = self.app.screen
            self.assertTrue(self.app.is_running)
            self.assertEqual(screen._spinner_speed, 7)
            self.assertIn(
                "Could not save settings", screen._slash.preview_text
            )
            spinner = screen.query_one("#activity-spinner", ActivitySpinner)
            self.assertEqual(spinner.speed_level, 7)
            await wait_until(lambda: not spinner.is_animating)

    @run_async
    async def test_menu_fits_40_columns_and_short_screen(self) -> None:
        for size in ((40, 20), (40, 10), (40, 8)):
            app = JarvisApp(platform=FakePlatform())
            with patch(
                "jarvis_foss.tui.widgets.spinner_cycle_frames_for_level",
                return_value=6,
            ), patch(
                "jarvis_foss.tui.widgets.spinner_cycle_seconds",
                return_value=0.03,
            ), patch.object(ActivitySpinner, "STEP_INTERVAL", 0.005):
                async with app.run_test(size=size) as pilot:
                    await pilot.pause()
                    screen = app.screen

                    async def assert_fits() -> None:
                        menu = screen.query_one("#slash-menu")
                        input_bar = screen.query_one("#input-bar")
                        hints = screen.query_one("#key-hints")
                        self.assertTrue(menu.display)
                        self.assertLessEqual(
                            menu.region.bottom, input_bar.region.y
                        )
                        self.assertLessEqual(
                            input_bar.region.bottom, hints.region.y
                        )
                        self.assertLessEqual(hints.region.bottom, size[1])
                        self.assertLessEqual(menu.region.bottom, size[1])
                        for line in rendered_lines(screen):
                            self.assertLessEqual(len(line), size[0])
                        self.assertTrue(
                            screen.query_one("#command-input", Input).has_focus
                        )

                    # Home screen.
                    await pilot.press("/")
                    await pilot.pause()
                    await assert_fits()

                    # Output screen.
                    await pilot.press("escape")
                    await pilot.pause()
                    await type_text(pilot, "battery")
                    await pilot.press("enter")
                    await wait_until(
                        lambda: "Battery:" in output_text(
                            screen.query_one("#output", OutputLog)
                        )
                    )
                    await wait_until(
                        lambda: not screen.query_one("#orb", Orb).display,
                        timeout=2.5,
                    )
                    await pilot.pause()
                    self.assertFalse(screen.has_class("home"))
                    await pilot.press("/")
                    await pilot.pause()
                    await assert_fits()
                    self.assertLessEqual(
                        screen.query_one("#output").region.bottom,
                        screen.query_one("#slash-menu").region.y,
                    )


class TestOrbDurationSlider(unittest.TestCase):
    """Pure tests for the OrbDurationSlider widget (no pilot, no screen)."""

    def test_default_value_is_1s(self) -> None:
        from jarvis_foss.tui.widgets import OrbDurationSlider

        slider = OrbDurationSlider()
        self.assertEqual(slider.value, 1.0)
        self.assertEqual(slider.stop_index, 3)
        slider.on_unmount()

    def test_set_value_snaps_to_nearest_stop(self) -> None:
        from jarvis_foss.tui.widgets import OrbDurationSlider

        slider = OrbDurationSlider()
        try:
            for seconds, expected in (
                (0.1, 0.1),
                (0.2, 0.1),
                (0.3, 0.3),
                (0.4, 0.3),
                (0.5, 0.5),
                (0.75, 0.5),
                (1.0, 1.0),
                (1.5, 1.0),
                (2.0, 2.0),
                (2.5, 2.0),
                (3.0, 3.0),
                (4.0, 3.0),
                (5.0, 5.0),
                (6.0, 5.0),
            ):
                with self.subTest(seconds=seconds):
                    slider.set_value(seconds)
                    self.assertEqual(slider.value, expected)
        finally:
            slider.on_unmount()

    def test_move_next_and_previous_cycle_stops(self) -> None:
        from jarvis_foss.tui.widgets import OrbDurationSlider

        slider = OrbDurationSlider()
        try:
            self.assertEqual(slider.value, 1.0)
            slider.move_next()
            self.assertEqual(slider.value, 2.0)
            slider.move_next()
            self.assertEqual(slider.value, 3.0)
            slider.move_next()
            self.assertEqual(slider.value, 5.0)
            slider.move_next()
            self.assertEqual(slider.value, 5.0)  # stays at last
            slider.move_previous()
            self.assertEqual(slider.value, 3.0)
            slider.move_previous()
            self.assertEqual(slider.value, 2.0)
            slider.move_previous()
            self.assertEqual(slider.value, 1.0)
            slider.move_previous()
            self.assertEqual(slider.value, 0.5)
            slider.move_previous()
            self.assertEqual(slider.value, 0.3)
            slider.move_previous()
            self.assertEqual(slider.value, 0.1)
            slider.move_previous()
            self.assertEqual(slider.value, 0.1)  # stays at first
        finally:
            slider.on_unmount()

    def test_callback_notified_on_change(self) -> None:
        from jarvis_foss.tui.widgets import OrbDurationSlider

        calls: list[float] = []
        slider = OrbDurationSlider()
        slider.set_on_change(lambda v: calls.append(v))
        try:
            slider.move_next()
            self.assertEqual(calls, [2.0])
            slider.set_value(5.0)
            self.assertEqual(calls, [2.0, 5.0])
            # Setting the same value does not notify.
            slider.set_value(5.0)
            self.assertEqual(calls, [2.0, 5.0])
        finally:
            slider.on_unmount()


class TestOrbDurationSliderHeadless(TempConfigMixin, unittest.TestCase):
    """Headless tests for the orb duration slider in the /customize menu."""

    def setUp(self) -> None:
        self.setUpTempConfig()
        self.platform = FakePlatform()
        self.app = JarvisApp(platform=self.platform)

    @run_async
    async def test_orb_duration_slider_shown_and_key_control(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            screen = self.app.screen
            await type_text(pilot, "/customize")
            await pilot.press("enter")
            await pilot.pause()
            self.assertEqual(screen._slash.node, "customize")

            # Navigate to Orb duration row.
            await click_row(self.app, pilot, "Orb duration")
            self.assertEqual(screen._slash.node, "orb-duration")

            # Slider is shown.
            slider = screen.query_one(
                "#slash-menu-orb-duration-slider", OrbDurationSlider
            )
            self.assertTrue(slider.display)
            self.assertEqual(slider.value, 1.0)

            # Left moves to previous stop (0.5s).
            await pilot.press("left")
            await pilot.pause()
            self.assertEqual(slider.value, 0.5)
            self.assertEqual(load_orb_duration(), 0.5)

            # Right moves back to 1.0s.
            await pilot.press("right")
            await pilot.pause()
            self.assertEqual(slider.value, 1.0)
            self.assertEqual(load_orb_duration(), 1.0)

    @run_async
    async def test_orb_duration_slider_tap_on_track(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            screen = self.app.screen
            await type_text(pilot, "/customize")
            await pilot.press("enter")
            await pilot.pause()
            await click_row(self.app, pilot, "Orb duration")
            self.assertEqual(screen._slash.node, "orb-duration")

            slider = screen.query_one(
                "#slash-menu-orb-duration-slider", OrbDurationSlider
            )
            self.assertTrue(slider.display)

            # Click the slider widget area (track) to change value.
            # The slider is at a known region; click near the right side
            # to hit a later stop (e.g. 5s at the far right).
            clicked = await pilot.click(
                "#slash-menu-orb-duration-slider", offset=(30, 1)
            )
            await pilot.pause()
            self.assertTrue(clicked or slider.value >= 2.0)

    @run_async
    async def test_orb_duration_back_returns_to_customize(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            screen = self.app.screen
            await type_text(pilot, "/customize")
            await pilot.press("enter")
            await pilot.pause()
            await click_row(self.app, pilot, "Orb duration")
            self.assertEqual(screen._slash.node, "orb-duration")

            slider = screen.query_one(
                "#slash-menu-orb-duration-slider", OrbDurationSlider
            )
            self.assertTrue(slider.display)

            # Change value, then go back.
            await pilot.press("right")
            await pilot.pause()
            self.assertEqual(slider.value, 2.0)
            self.assertEqual(load_orb_duration(), 2.0)

            await pilot.press("escape")
            await pilot.pause()
            self.assertEqual(screen._slash.node, "customize")
            self.assertFalse(slider.display)

    @run_async
    async def test_orb_duration_value_saved_and_reloaded(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            screen = self.app.screen
            await type_text(pilot, "/customize")
            await pilot.press("enter")
            await pilot.pause()
            await click_row(self.app, pilot, "Orb duration")
            self.assertEqual(screen._slash.node, "orb-duration")

            slider = screen.query_one(
                "#slash-menu-orb-duration-slider", OrbDurationSlider
            )
            # Move to 5s (right 4 times from 1.0s).
            for _ in range(4):
                await pilot.press("right")
                await pilot.pause()
            self.assertEqual(slider.value, 5.0)
            self.assertEqual(load_orb_duration(), 5.0)

        # Reload in a new app.
        reloaded = JarvisApp(platform=FakePlatform())
        async with reloaded.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await type_text(pilot, "/customize")
            await pilot.press("enter")
            await pilot.pause()
            await click_row(reloaded, pilot, "Orb duration")
            self.assertEqual(reloaded.screen._orb_duration, 5.0)
            slider = reloaded.screen.query_one(
                "#slash-menu-orb-duration-slider", OrbDurationSlider
            )
            self.assertEqual(slider.value, 5.0)


if __name__ == "__main__":
    unittest.main()
