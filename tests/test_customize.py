"""Tests for the /customize menu, settings persistence, and spinner speed."""

from __future__ import annotations

import asyncio
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from textual.widgets import Input

from jarvis_foss.tui.app import JarvisApp
from jarvis_foss.tui.customize import build_customize_menu
from jarvis_foss.tui.screens import HELP_TEXT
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
        self.assertTrue(
            str(settings_path()).startswith(str(self.config_root))
        )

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
                # Advancing a full cycle takes the same tick count at any width.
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


class TestCustomizeHeadless(TempConfigMixin, unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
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

    async def _submit(self, pilot, app: JarvisApp, text: str) -> None:
        self._submit_now(app, text)
        await pilot.pause(0.01)

    def _submit_now(self, app: JarvisApp, text: str) -> None:
        screen = app.screen
        input_widget = screen.query_one("#command-input", Input)
        input_widget.value = text
        input_widget.focus()
        screen.on_input_submitted(Input.Submitted(input_widget, text))

    async def _open_speed(self, pilot, app: JarvisApp) -> None:
        await self._submit(pilot, app, "/customize")
        await pilot.wait_for_animation()
        await self._submit(pilot, app, "1")
        await self._submit(pilot, app, "1")

    async def _wait_until(self, predicate, timeout: float = 1.0) -> None:
        deadline = asyncio.get_running_loop().time() + timeout
        while not predicate():
            if asyncio.get_running_loop().time() >= deadline:
                self.fail("Timed out waiting for condition")
            await asyncio.sleep(0.005)

    async def test_menu_navigation_b_and_q(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            screen = self.app.screen
            await self._submit(pilot, self.app, "/customize")
            await pilot.wait_for_animation()
            output = screen.query_one("#output", OutputLog)
            text = output_text(output)
            self.assertIn("Customization", text)
            self.assertIn("1. Spinner animation", text)
            self.assertIn("b Back  q Close", text)
            self.assertTrue(screen._menu.active)
            self.assertEqual(screen._menu.current_node, "root")

            # Invalid root choice changes nothing.
            await self._submit(pilot, self.app, "9")
            text = output_text(output)
            self.assertIn("Invalid choice", text)
            self.assertEqual(screen._menu.current_node, "root")

            await self._submit(pilot, self.app, "1")
            text = output_text(output)
            self.assertIn("Spinner animation", text)
            self.assertIn("1. Speed", text)
            self.assertEqual(screen._menu.current_node, "spinner")

            await self._submit(pilot, self.app, "1")
            text = output_text(output)
            self.assertIn("Speed 1-10 (current: 5)", text)
            self.assertEqual(screen._menu.current_node, "speed")

            await self._submit(pilot, self.app, "b")
            self.assertEqual(screen._menu.current_node, "spinner")
            await self._submit(pilot, self.app, "B")
            self.assertEqual(screen._menu.current_node, "root")
            await self._submit(pilot, self.app, "b")
            self.assertFalse(screen._menu.active)
            self.assertIn("Menu closed.", output_text(output))

            # q closes the menu as well.
            await self._submit(pilot, self.app, "/customize")
            await pilot.wait_for_animation()
            await self._submit(pilot, self.app, "q")
            self.assertFalse(screen._menu.active)

    async def test_invalid_speed_shows_error_and_changes_nothing(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            screen = self.app.screen
            await self._open_speed(pilot, self.app)
            spinner = screen.query_one("#activity-spinner", ActivitySpinner)
            output = screen.query_one("#output", OutputLog)

            for raw in ("abc", "0", "11", "5.0", ""):
                with self.subTest(raw=raw):
                    before_len = len(output.lines)
                    await self._submit(pilot, self.app, raw)
                    new_text = "\n".join(
                        line.text for line in output.lines[before_len:]
                    )
                    self.assertIn("Invalid speed", new_text)
                    self.assertEqual(screen._spinner_speed, 5)
                    self.assertEqual(spinner.speed_level, 5)
                    self.assertEqual(screen._menu.current_node, "speed")
                    self.assertFalse(settings_path().exists())

            await self._submit(pilot, self.app, "b")
            self.assertIn("1. Speed", output_text(output))
            self.assertEqual(screen._menu.current_node, "spinner")

    async def test_valid_speed_confirms_previews_and_stays_on_prompt(
        self,
    ) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            screen = self.app.screen
            await self._open_speed(pilot, self.app)
            spinner = screen.query_one("#activity-spinner", ActivitySpinner)
            output = screen.query_one("#output", OutputLog)

            self._submit_now(self.app, "7")
            text = output_text(output)
            self.assertIn("Spinner speed set to 7 (2.8s).", text)
            self.assertIn("Speed 1-10 (current: 7)", text)
            self.assertEqual(screen._menu.current_node, "speed")
            self.assertEqual(screen._spinner_speed, 7)
            self.assertEqual(spinner.speed_level, 7)
            self.assertAlmostEqual(
                spinner.cycle_frames * spinner.step_interval,
                spinner.cycle_seconds,
            )
            self.assertEqual(load_spinner_speed(), 7)
            # Preview runs once and then hides on its own.
            self.assertTrue(spinner.is_animating)
            self.assertTrue(spinner.display)
            await self._wait_until(lambda: not spinner.is_animating)
            self.assertFalse(spinner.display)

            # A second speed change works without leaving the prompt.
            self._submit_now(self.app, "10")
            self.assertIn(
                "Spinner speed set to 10 (1.6s).",
                output_text(output),
            )
            self.assertIn("Speed 1-10 (current: 10)", output_text(output))
            self.assertEqual(load_spinner_speed(), 10)
            await self._wait_until(lambda: not spinner.is_animating)

    async def test_plain_input_menu_never_calls_parser_or_router(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            screen = self.app.screen
            router = screen._router
            output = screen.query_one("#output", OutputLog)
            await self._submit(pilot, self.app, "/customize")
            await pilot.wait_for_animation()
            with patch.object(
                router,
                "execute_raw",
                side_effect=AssertionError("router must not be called"),
            ), patch.object(
                router,
                "execute",
                side_effect=AssertionError("router must not be called"),
            ), patch(
                "jarvis_foss.core.parser.parse_command",
                side_effect=AssertionError("parser must not be called"),
            ):
                await self._submit(pilot, self.app, "battery")
                await self._submit(pilot, self.app, "1")
                await self._submit(pilot, self.app, "1")
                await self._submit(pilot, self.app, "5")
                await self._submit(pilot, self.app, "b")
                await self._submit(pilot, self.app, "q")
            text = output_text(output)
            self.assertIn("Invalid choice", text)
            self.assertIn("Spinner speed set to 5", text)
            self.assertFalse(screen._menu.active)
            spinner = screen.query_one("#activity-spinner", ActivitySpinner)
            self.assertEqual(spinner.running_count, 0)
            await self._wait_until(lambda: not spinner.is_animating)

            # Once closed, plain input reaches the backend again.
            await self._submit(pilot, self.app, "battery")
            self.assertIn("Battery: 50%", output_text(output))

    async def test_slash_command_closes_menu_and_still_works(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            screen = self.app.screen
            await self._open_speed(pilot, self.app)
            self.assertTrue(screen._menu.active)

            await self._submit(pilot, self.app, "/help")
            self.assertFalse(screen._menu.active)
            output = screen.query_one("#output", OutputLog)
            self.assertIn("/customize", output_text(output))

            await self._submit(pilot, self.app, "battery")
            self.assertIn("Battery: 50%", output_text(output))

    async def test_corrupt_settings_file_falls_back_to_5_in_app(self) -> None:
        path = settings_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{broken", encoding="utf-8")
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await self._open_speed(pilot, self.app)
            output = self.app.screen.query_one("#output", OutputLog)
            self.assertIn("Speed 1-10 (current: 5)", output_text(output))
            spinner = self.app.screen.query_one(
                "#activity-spinner", ActivitySpinner
            )
            self.assertEqual(spinner.speed_level, 5)

    async def test_saved_speed_reloads_in_new_app(self) -> None:
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await self._open_speed(pilot, self.app)
            self._submit_now(self.app, "7")
            self.assertEqual(load_spinner_speed(), 7)
            spinner = self.app.screen.query_one(
                "#activity-spinner", ActivitySpinner
            )
            await self._wait_until(lambda: not spinner.is_animating)

        reloaded = JarvisApp(platform=FakePlatform())
        async with reloaded.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await self._open_speed(pilot, reloaded)
            output = reloaded.screen.query_one("#output", OutputLog)
            self.assertIn("Speed 1-10 (current: 7)", output_text(output))
            spinner = reloaded.screen.query_one(
                "#activity-spinner", ActivitySpinner
            )
            self.assertEqual(spinner.speed_level, 7)
            self.assertAlmostEqual(
                spinner.cycle_frames * spinner.step_interval,
                spinner.cycle_seconds,
            )

    async def test_write_error_shows_message_and_does_not_crash(self) -> None:
        self.config_root.mkdir(parents=True, exist_ok=True)
        (self.config_root / "jarvis-foss").write_text(
            "blocked", encoding="utf-8"
        )
        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await self._open_speed(pilot, self.app)
            self._submit_now(self.app, "8")
            output = self.app.screen.query_one("#output", OutputLog)
            text = output_text(output)
            self.assertIn("Spinner speed set to 8", text)
            self.assertIn("Could not save settings", text)
            self.assertIn("Speed 1-10 (current: 8)", text)
            self.assertTrue(self.app.is_running)
            spinner = self.app.screen.query_one(
                "#activity-spinner", ActivitySpinner
            )
            self.assertEqual(spinner.speed_level, 8)
            await self._wait_until(lambda: not spinner.is_animating)

    async def test_menu_fits_40_columns_and_help_lists_customize(self) -> None:
        self.assertIn("/customize", HELP_TEXT)
        for line in HELP_TEXT.splitlines():
            self.assertLessEqual(len(line), 40)

        menu = build_customize_menu(
            lambda: {"spinner_speed": 5}, lambda key, value: []
        )
        lines = menu.open()
        lines += menu.handle("1")
        lines += menu.handle("1")
        for line in lines:
            self.assertLessEqual(len(line), 40)

        async with self.app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await self._open_speed(pilot, self.app)
            screen = self.app.screen
            strips = screen._compositor.render_strips(screen.size)
            for strip in strips:
                self.assertLessEqual(len(strip.text), 40)


if __name__ == "__main__":
    unittest.main()
