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
from jarvis_foss.tui.settings import (
    DEFAULT_SPINNER_SPEED,
    SPINNER_SPEED_SECONDS,
    load_settings,
    load_spinner_speed,
    normalize_spinner_speed,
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
        self.assertEqual(load_settings(), {"spinner_speed": 5})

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
                    await pilot.pause(0.3)
                    self.assertFalse(screen.has_class("home"))
                    await pilot.press("/")
                    await pilot.pause()
                    await assert_fits()
                    self.assertLessEqual(
                        screen.query_one("#output").region.bottom,
                        screen.query_one("#slash-menu").region.y,
                    )


if __name__ == "__main__":
    unittest.main()
