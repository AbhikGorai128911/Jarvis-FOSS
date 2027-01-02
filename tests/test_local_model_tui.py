"""Settings, /customize menu, and thinking-orb tests for the local model."""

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

from jarvis_foss.core.router import CommandRouter
from jarvis_foss.tui.app import JarvisApp
from jarvis_foss.tui.settings import (
    DEFAULT_LOCAL_MODEL,
    load_local_model,
    load_settings,
    load_spinner_speed,
    normalize_local_model,
    save_local_model,
    save_spinner_speed,
    settings_path,
)
from jarvis_foss.tui.slash_menu import SlashMenuController, render_row
from jarvis_foss.tui.widgets import (
    ActivitySpinner,
    ORB_FRAME_INTERVAL,
    ORB_THINKING_FRAME_INTERVAL,
    SPINNER_REFRESH_INTERVAL,
    Orb,
    OutputLog,
)
from tests.fake_platform import FakePlatform


def output_text(output: OutputLog) -> str:
    return "\n".join(line.text for line in output.lines)


def rendered_text(screen) -> str:
    strips = screen._compositor.render_strips(screen.size)
    return "\n".join(strip.text for strip in strips)


async def type_text(pilot, text: str) -> None:
    keys = ["space" if ch == " " else ch for ch in text]
    if keys:
        await pilot.press(*keys)
        await pilot.pause()


async def wait_until(predicate, timeout: float = 1.0) -> None:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while not predicate():
        if loop.time() >= deadline:
            raise AssertionError("Timed out waiting for condition")
        await asyncio.sleep(0.01)


def run_async(fn):
    @functools.wraps(fn)
    def wrapper(self):
        asyncio.run(fn(self))

    return wrapper


class TempConfigMixin:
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


class TestLocalModelSettings(TempConfigMixin, unittest.TestCase):
    def setUp(self) -> None:
        self.setUpTempConfig()

    def test_default_off_and_strict_normalization(self) -> None:
        self.assertFalse(DEFAULT_LOCAL_MODEL)
        self.assertFalse(load_local_model())
        self.assertFalse(load_settings()["local_model"])
        self.assertTrue(normalize_local_model(True))
        for value in (False, 0, 1, "true", "false", "on", None, [], {}):
            with self.subTest(value=value):
                self.assertFalse(normalize_local_model(value))

    def test_save_load_preserves_settings_and_bad_values_default_off(self) -> None:
        self.assertIsNone(save_spinner_speed(7))
        self.assertIsNone(save_local_model(True))
        self.assertTrue(load_local_model())
        self.assertEqual(load_spinner_speed(), 7)
        data = json.loads(settings_path().read_text(encoding="utf-8"))
        self.assertIs(data["local_model"], True)
        self.assertEqual(data["spinner_speed"], 7)

        path = settings_path()
        for raw, expected in (
            ('{"local_model": "yes", "spinner_speed": 4}', False),
            ('{"local_model": 1, "spinner_speed": 4}', False),
            ('{"local_model": true, "spinner_speed": 4}', True),
            ("[]", False),
            ("{not json", False),
        ):
            with self.subTest(raw=raw):
                path.write_text(raw, encoding="utf-8")
                self.assertIs(load_local_model(), expected)
                self.assertIs(load_settings()["local_model"], expected)

    def test_write_error_returns_message_without_raising(self) -> None:
        self.config_root.mkdir(parents=True, exist_ok=True)
        (self.config_root / "jarvis-foss").write_text(
            "not a directory", encoding="utf-8"
        )
        error = save_local_model(True)
        self.assertIsNotNone(error)
        self.assertIn("Could not save settings", error)


class TestLocalModelSlashMenu(unittest.TestCase):
    def test_customize_local_model_row_and_toggle(self) -> None:
        state = {"on": False}
        saved: list[bool] = []

        def save(value: bool):
            saved.append(value)
            state["on"] = value
            return None

        controller = SlashMenuController(
            lambda: 5,
            lambda level: None,
            lambda level: None,
            lambda level: None,
            get_saved_local_model=lambda: state["on"],
            save_local_model=save,
        )
        controller.open_customize()
        row = next(
            row for row in controller.rows if row.label == "Local model"
        )
        self.assertEqual(row.description, "Off")
        for menu_row in controller.rows:
            self.assertLessEqual(len(render_row(menu_row).plain), 36)

        result = controller.select_key("customize-local-model")
        self.assertTrue(result.handled)
        self.assertEqual(controller.node, "local-model")
        self.assertEqual(
            [menu_row.label for menu_row in controller.rows],
            ["< Back", "Off", "On"],
        )
        self.assertEqual(
            [menu_row.label for menu_row in controller.rows if menu_row.current],
            ["Off"],
        )
        self.assertEqual(controller.highlighted_row.label, "Off")
        for menu_row in controller.rows:
            self.assertLessEqual(len(render_row(menu_row).plain), 36)
        self.assertLessEqual(len(controller.preview_text), 36)

        controller.select_key("local-model-on")
        self.assertEqual(saved, [True])
        self.assertTrue(state["on"])
        self.assertEqual(
            [menu_row.label for menu_row in controller.rows if menu_row.current],
            ["On"],
        )
        self.assertEqual(controller.highlighted_row.label, "On")

        controller.select_key("local-model-off")
        self.assertEqual(saved, [True, False])
        self.assertFalse(state["on"])
        self.assertEqual(
            [menu_row.label for menu_row in controller.rows if menu_row.current],
            ["Off"],
        )
        self.assertEqual(controller.highlighted_row.label, "Off")

        # Starting from a saved On highlights On in the submenu.
        state["on"] = True
        controller.open_customize()
        row = next(
            row for row in controller.rows if row.label == "Local model"
        )
        self.assertEqual(row.description, "On")
        controller.select_key("customize-local-model")
        self.assertEqual(
            [menu_row.label for menu_row in controller.rows if menu_row.current],
            ["On"],
        )
        self.assertEqual(controller.highlighted_row.label, "On")


class BlockingModelClient:
    def __init__(self) -> None:
        self.started = asyncio.Event()
        self.release = asyncio.Event()
        self.queries: list[str] = []

    async def query(self, text: str):
        self.queries.append(text)
        self.started.set()
        await self.release.wait()
        return [{"name": "battery.get", "args": {}}]

    async def close(self) -> None:
        return None


class ClosingModelClient:
    def __init__(self) -> None:
        self.closed = 0

    async def close(self) -> None:
        self.closed += 1


class TimedModelClient:
    def __init__(self) -> None:
        self.last_load_seconds = 0.42
        self.last_request_seconds = 1.25

    async def query(self, text: str):
        return [{"name": "battery.get", "args": {}}]

    async def close(self) -> None:
        return None


class TestLocalModelHeadless(TempConfigMixin, unittest.TestCase):
    def setUp(self) -> None:
        self.setUpTempConfig()

    @run_async
    async def test_toggle_on_saves_and_reloads(self) -> None:
        app = JarvisApp(platform=FakePlatform())
        async with app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            screen = app.screen
            self.assertFalse(screen._local_model)
            self.assertFalse(screen._router.local_model_enabled)

            await type_text(pilot, "/customize")
            await pilot.press("enter")
            await pilot.pause()
            self.assertEqual(screen._slash.node, "customize")
            self.assertIn("Local model", rendered_text(screen))

            # Starting highlight is Spinner animation; move to Local model.
            for _ in range(3):
                await pilot.press("down")
            await pilot.pause()
            self.assertEqual(
                screen._slash.highlighted_row.label, "Local model"
            )
            await pilot.press("enter")
            await pilot.pause()
            self.assertEqual(screen._slash.node, "local-model")
            self.assertEqual(
                [row.label for row in screen._slash.rows],
                ["< Back", "Off", "On"],
            )
            self.assertEqual(screen._slash.highlighted_row.label, "Off")

            await pilot.press("down")
            await pilot.pause()
            self.assertEqual(screen._slash.highlighted_row.label, "On")
            await pilot.press("enter")
            await pilot.pause()
            self.assertTrue(load_local_model())
            self.assertTrue(screen._local_model)
            self.assertTrue(screen._router.local_model_enabled)
            self.assertEqual(
                [row.label for row in screen._slash.rows if row.current],
                ["On"],
            )
            self.assertEqual(screen._slash.highlighted_row.label, "On")

        reloaded = JarvisApp(platform=FakePlatform())
        async with reloaded.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            screen = reloaded.screen
            self.assertTrue(screen._local_model)
            self.assertTrue(screen._router.local_model_enabled)
            await type_text(pilot, "/customize")
            await pilot.press("enter")
            await pilot.pause()
            row = next(
                row
                for row in screen._slash.rows
                if row.label == "Local model"
            )
            self.assertEqual(row.description, "On")

    @run_async
    async def test_toggle_off_closes_client_and_persists(self) -> None:
        self.assertIsNone(save_local_model(True))
        app = JarvisApp(platform=FakePlatform())
        async with app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            screen = app.screen
            self.assertTrue(screen._local_model)
            self.assertTrue(screen._router.local_model_enabled)
            client = ClosingModelClient()
            screen._router.local_model_client = client

            await type_text(pilot, "/customize")
            await pilot.press("enter")
            await pilot.pause()
            for _ in range(3):
                await pilot.press("down")
            await pilot.press("enter")
            await pilot.pause()
            self.assertEqual(screen._slash.node, "local-model")
            self.assertEqual(screen._slash.highlighted_row.label, "On")

            await pilot.press("up")
            await pilot.pause()
            self.assertEqual(screen._slash.highlighted_row.label, "Off")
            await pilot.press("enter")
            await pilot.pause()
            await wait_until(lambda: client.closed >= 1, timeout=1.0)
            self.assertFalse(load_local_model())
            self.assertFalse(screen._local_model)
            self.assertFalse(screen._router.local_model_enabled)
            self.assertEqual(
                [row.label for row in screen._slash.rows if row.current],
                ["Off"],
            )

    @run_async
    async def test_orb_animates_while_model_thinks_on_output_screen(
        self,
    ) -> None:
        with (
            patch("jarvis_foss.tui.screens.ORB_SHRINK_DURATION", 0.03),
            patch("jarvis_foss.tui.screens.ORB_PLAY_DURATION", 0.03),
            patch("jarvis_foss.tui.screens.ORB_FLY_DURATION", 0.03),
            patch("jarvis_foss.tui.screens.ORB_STEP_INTERVAL", 0.005),
        ):
            app = JarvisApp(platform=FakePlatform())
            async with app.run_test(size=(40, 20)) as pilot:
                await pilot.pause()
                screen = app.screen
                input_widget = screen.query_one("#command-input", Input)
                input_widget.value = "battery"
                input_widget.focus()
                await pilot.press("enter")
                orb = screen.query_one("#orb", Orb)
                await wait_until(
                    lambda: "Battery:"
                    in output_text(screen.query_one("#output", OutputLog))
                    and not orb.display,
                    timeout=2.0,
                )
                self.assertFalse(screen._is_home)

                client = BlockingModelClient()
                screen._router.local_model_client = client
                screen._router.local_model_enabled = True
                input_widget = screen.query_one("#command-input", Input)
                input_widget.value = "how much juice do I have left"
                input_widget.focus()
                await pilot.press("enter")
                await wait_until(
                    lambda: client.started.is_set(), timeout=1.0
                )
                await wait_until(
                    lambda: orb.display and orb.is_animating, timeout=1.0
                )
                self.assertTrue(screen._model_thinking)
                spinner = screen.query_one(
                    "#activity-spinner", ActivitySpinner
                )
                self.assertGreaterEqual(
                    ORB_THINKING_FRAME_INTERVAL, 1.0 / 8.0
                )
                self.assertEqual(
                    orb.frame_interval, ORB_THINKING_FRAME_INTERVAL
                )
                self.assertEqual(
                    spinner.refresh_interval,
                    ORB_THINKING_FRAME_INTERVAL,
                )
                self.assertTrue(spinner.is_thinking)

                client.release.set()
                await wait_until(
                    lambda: not screen._model_thinking and not orb.display,
                    timeout=1.0,
                )
                self.assertEqual(orb.frame_interval, ORB_FRAME_INTERVAL)
                self.assertFalse(spinner.is_thinking)
                self.assertEqual(
                    spinner.refresh_interval, SPINNER_REFRESH_INTERVAL
                )
                await wait_until(
                    lambda: app._platform.battery_calls == 2, timeout=1.0
                )

    @run_async
    async def test_orb_parks_at_status_bar_during_home_thinking(
        self,
    ) -> None:
        with (
            patch("jarvis_foss.tui.screens.ORB_SHRINK_DURATION", 0.03),
            patch("jarvis_foss.tui.screens.ORB_PLAY_DURATION", 0.03),
            patch("jarvis_foss.tui.screens.ORB_FLY_DURATION", 0.03),
            patch("jarvis_foss.tui.screens.ORB_STEP_INTERVAL", 0.005),
        ):
            platform = FakePlatform()
            app = JarvisApp(platform=platform)
            async with app.run_test(size=(40, 20)) as pilot:
                await pilot.pause()
                screen = app.screen
                client = BlockingModelClient()
                screen._router.local_model_client = client
                screen._router.local_model_enabled = True

                input_widget = screen.query_one("#command-input", Input)
                input_widget.value = "how much juice do I have left"
                input_widget.focus()
                await pilot.press("enter")
                await wait_until(
                    lambda: client.started.is_set(), timeout=1.0
                )
                orb = screen.query_one("#orb", Orb)
                await wait_until(
                    lambda: screen._model_thinking
                    and screen._orb_task is None
                    and orb.display,
                    timeout=2.0,
                )
                self.assertTrue(orb.display)
                self.assertTrue(orb.is_animating)
                self.assertEqual(
                    orb.frame_interval, ORB_THINKING_FRAME_INTERVAL
                )
                spinner = screen.query_one(
                    "#activity-spinner", ActivitySpinner
                )
                self.assertTrue(spinner.is_thinking)
                self.assertEqual(platform.battery_calls, 0)

                client.release.set()
                await wait_until(
                    lambda: not screen._model_thinking and not orb.display,
                    timeout=1.0,
                )
                self.assertEqual(orb.frame_interval, ORB_FRAME_INTERVAL)
                self.assertFalse(spinner.is_thinking)
                await wait_until(
                    lambda: platform.battery_calls == 1, timeout=1.0
                )
                await wait_until(
                    lambda: "Battery:"
                    in output_text(screen.query_one("#output", OutputLog)),
                    timeout=1.0,
                )

    @run_async
    async def test_debug_shows_model_load_and_request_times(self) -> None:
        app = JarvisApp(platform=FakePlatform())
        async with app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            screen = app.screen
            screen._router.local_model_client = TimedModelClient()
            screen._router.local_model_enabled = True

            async def submit(text: str) -> None:
                input_widget = screen.query_one("#command-input", Input)
                input_widget.value = text
                input_widget.focus()
                await pilot.press("enter")
                await pilot.pause()

            await submit("how much juice do I have left")
            output = screen.query_one("#output", OutputLog)
            await wait_until(
                lambda: app._platform.battery_calls == 1, timeout=1.0
            )
            self.assertNotIn("Model load:", output_text(output))
            self.assertNotIn("Model request:", output_text(output))

            await submit("/debug")
            await wait_until(
                lambda: "Debug mode ON." in output_text(output),
                timeout=1.0,
            )
            await submit("how much juice do I have left")
            await wait_until(
                lambda: app._platform.battery_calls == 2
                and "Model request: 1.25s" in output_text(output),
                timeout=1.0,
            )
            text = output_text(output)
            self.assertIn("Model load: 0.42s", text)
            self.assertIn("Model request: 1.25s", text)

    @run_async
    async def test_app_unmount_shuts_down_local_model(self) -> None:
        client = ClosingModelClient()
        router = CommandRouter(
            FakePlatform(),
            local_model_enabled=True,
            local_model_client=client,
        )
        app = JarvisApp(platform=FakePlatform())
        app._router = router
        await app.on_unmount()
        self.assertEqual(client.closed, 1)


if __name__ == "__main__":
    unittest.main()
