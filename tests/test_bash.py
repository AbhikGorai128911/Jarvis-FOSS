"""Tests for the /bash screen, using a real bash and rendered rows."""

from __future__ import annotations

import asyncio
import os
import shutil
import unittest

from textual import events

from jarvis_foss.platforms.shell import ShellParser, clean_line
from jarvis_foss.tui.app import JarvisApp
from jarvis_foss.tui.bash_screen import BashInput, BashScreen
from jarvis_foss.tui.widgets import OutputLog
from tests.fake_platform import FakePlatform


def rows(screen) -> list[str]:
    return [strip.text for strip in screen._compositor.render_strips()]


def log(screen) -> str:
    return "\n".join(
        line.text.rstrip() for line in screen.query_one(OutputLog).lines
    )


async def wait_for(predicate, timeout: float = 10.0) -> None:
    deadline = asyncio.get_running_loop().time() + timeout
    while not predicate():
        if asyncio.get_running_loop().time() >= deadline:
            raise AssertionError("Timed out waiting for condition")
        await asyncio.sleep(0.02)


async def phone_ctrl(app, pilot, letter: str) -> None:
    """Send Ctrl+letter the way the phone does: with the letter attached."""
    app.post_message(events.Key(f"ctrl+{letter}", letter))
    await pilot.pause(0.1)


async def type_line(pilot, text: str) -> None:
    names = {" ": "space"}
    await pilot.press(*(names.get(ch, ch) for ch in text), "enter")


async def open_bash(app, pilot) -> BashScreen:
    await type_line(pilot, "/bash")
    await wait_for(lambda: isinstance(app.screen, BashScreen))
    screen = app.screen
    await wait_for(
        lambda: screen._shell is not None and screen._shell.parser.ready
    )
    return screen


async def run(pilot, screen, command: str) -> None:
    screen.query_one(BashInput).value = command
    await pilot.press("enter")


class ParserTests(unittest.TestCase):
    def test_noise_before_first_prompt_is_dropped(self):
        parser = ShellParser("abc")
        events_ = parser.feed(b"noise\n\x1b]777;abc;/tmp\x07hi\r\n")
        self.assertEqual(events_, [("prompt", "/tmp"), ("line", "hi")])

    def test_marker_split_between_reads(self):
        parser = ShellParser("abc")
        self.assertEqual(parser.feed(b"\x1b]777;ab"), [])
        self.assertEqual(parser.feed(b"c;/a\x07"), [("prompt", "/a")])

    def test_clean_line(self):
        self.assertEqual(clean_line("\x1b[31mred\x1b[0m\r"), "red")
        self.assertEqual(clean_line("10%\r100%\r"), "100%")


@unittest.skipUnless(shutil.which("bash"), "bash not available")
class BashScreenTests(unittest.IsolatedAsyncioTestCase):
    async def test_layout_rows_and_typed_text_are_visible(self):
        app = JarvisApp(platform=FakePlatform())
        async with app.run_test(size=(40, 20)) as pilot:
            screen = await open_bash(app, pilot)
            await pilot.press("l", "s")
            await pilot.pause()
            lines = rows(screen)
            prompt_row = next(
                i for i, row in enumerate(lines) if "bash-shell ❯❯❯ ls" in row
            )
            self.assertEqual(prompt_row, 20 - 4)
            self.assertIn("^D Home", lines[-1])
            self.assertIn(os.path.basename(os.getcwd()), lines[0])

    async def test_output_cd_and_variables_persist(self):
        app = JarvisApp(platform=FakePlatform())
        async with app.run_test(size=(56, 30)) as pilot:
            screen = await open_bash(app, pilot)
            await run(pilot, screen, "cd /; X=hello")
            await wait_for(lambda: not screen._busy)
            await run(pilot, screen, "echo $X $PWD")
            await wait_for(lambda: "hello /" in log(screen))
            self.assertIn("> echo $X $PWD", log(screen))
            self.assertEqual(rows(screen)[0].strip().lstrip("▌┃█ "), "/")

    async def test_backspace_and_history(self):
        app = JarvisApp(platform=FakePlatform())
        async with app.run_test(size=(56, 30)) as pilot:
            screen = await open_bash(app, pilot)
            box = screen.query_one(BashInput)
            await pilot.press("p", "w", "d", "x", "backspace", "enter")
            await wait_for(lambda: not screen._busy)
            await pilot.press("up")
            self.assertEqual(box.value, "pwd")
            await pilot.press("down")
            self.assertEqual(box.value, "")

    async def test_ctrl_c_interrupts_and_types_nothing(self):
        app = JarvisApp(platform=FakePlatform())
        async with app.run_test(size=(56, 30)) as pilot:
            screen = await open_bash(app, pilot)
            await run(pilot, screen, "sleep 30")
            await pilot.pause(0.5)
            await phone_ctrl(app, pilot, "c")
            await wait_for(lambda: not screen._busy)
            self.assertIs(app.screen, screen)
            self.assertEqual(screen.query_one(BashInput).value, "")

    async def test_answer_a_question(self):
        app = JarvisApp(platform=FakePlatform())
        async with app.run_test(size=(56, 30)) as pilot:
            screen = await open_bash(app, pilot)
            await run(pilot, screen, 'read -p "y/n? " a; echo got=$a')
            await wait_for(lambda: "y/n?" in log(screen))
            await run(pilot, screen, "y")
            await wait_for(lambda: "got=y" in log(screen))

    async def test_password_is_masked_and_never_shown(self):
        app = JarvisApp(platform=FakePlatform())
        async with app.run_test(size=(56, 30)) as pilot:
            screen = await open_bash(app, pilot)
            box = screen.query_one(BashInput)
            await run(pilot, screen, 'read -s -p "Password: " p; echo ok')
            await wait_for(lambda: box.password)
            await run(pilot, screen, "s3cret")
            await wait_for(lambda: not screen._busy)
            self.assertNotIn("s3cret", log(screen))
            self.assertNotIn("s3cret", screen._history)

    async def test_heavy_output_stays_responsive(self):
        app = JarvisApp(platform=FakePlatform())
        async with app.run_test(size=(56, 30)) as pilot:
            screen = await open_bash(app, pilot)
            await run(pilot, screen, "yes")
            await pilot.pause(1.0)
            await phone_ctrl(app, pilot, "c")
            await wait_for(lambda: not screen._busy, timeout=20)

    async def test_ctrl_d_and_exit_go_home_and_reap_bash(self):
        app = JarvisApp(platform=FakePlatform())
        async with app.run_test(size=(56, 30)) as pilot:
            for leave in ("ctrl+d", "exit"):
                screen = await open_bash(app, pilot)
                shell = screen._shell
                if leave == "exit":
                    await run(pilot, screen, "exit")
                else:
                    await phone_ctrl(app, pilot, "d")
                await wait_for(
                    lambda: not isinstance(app.screen, BashScreen)
                )
                self.assertFalse(shell.running)


if __name__ == "__main__":
    unittest.main()
