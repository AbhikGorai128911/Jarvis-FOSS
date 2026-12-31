"""Tests for the /bash screen, using a real bash and rendered rows."""

from __future__ import annotations

import asyncio
import io
import os
import select
import shutil
import unittest
from collections import deque
from contextlib import contextmanager, redirect_stdout
from unittest.mock import patch

from rich.color import Color
from textual import events

from jarvis_foss.platforms.shell import (
    BASH_ENV_VAR,
    PassthroughWatcher,
    ShellParser,
    clean_line,
    run_passthrough,
)
from jarvis_foss.tui.app import (
    ALREADY_RUNNING_MESSAGE,
    JarvisApp,
    main,
)
from jarvis_foss.tui.bash_screen import BashInput, BashScreen
from jarvis_foss.tui.widgets import ActivitySpinner, OutputLog, sgr_to_rich_text
from tests.fake_platform import FakePlatform


def rows(screen) -> list[str]:
    return [strip.text for strip in screen._compositor.render_strips()]


def log(screen) -> str:
    return "\n".join(
        line.text.rstrip() for line in screen.query_one(OutputLog).lines
    )


def program_lines(screen):
    """Logged program output strips, without echoed commands."""
    echo_ids = getattr(screen, "_test_echoed_line_ids", set())
    return [
        line
        for line in screen.query_one(OutputLog).lines
        if id(line) not in echo_ids
    ]


def program_log(screen) -> str:
    """Logged program output, without the whole echoed ``> command``."""
    return "\n".join(line.text.rstrip() for line in program_lines(screen))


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
    output = screen.query_one(OutputLog)
    before = len(output.lines)
    screen.query_one(BashInput).value = command
    await pilot.press("enter")
    # The echo is written synchronously and may wrap over several strips;
    # remember all of them so program_log() ignores the entire command line.
    lines = output.lines
    target = "".join(("> " + command).split())
    combined = ""
    end = before
    while end < len(lines):
        combined += "".join(lines[end].text.split())
        end += 1
        if combined == target:
            break
    echo_ids = getattr(screen, "_test_echoed_line_ids", None)
    if echo_ids is None:
        echo_ids = set()
        screen._test_echoed_line_ids = echo_ids
    echo_ids.update(id(line) for line in lines[before:end])


class EntryPointTests(unittest.TestCase):
    def test_main_refuses_to_start_inside_bash_shell(self):
        with patch.dict(os.environ, {BASH_ENV_VAR: "1"}):
            output = io.StringIO()
            with (
                patch("jarvis_foss.tui.app.JarvisApp") as app_class,
                redirect_stdout(output),
            ):
                code = main([])
        self.assertEqual(code, 0)
        app_class.assert_not_called()
        self.assertEqual(
            output.getvalue().strip(), ALREADY_RUNNING_MESSAGE
        )

    def test_main_starts_app_outside_bash_shell(self):
        env = dict(os.environ)
        env.pop(BASH_ENV_VAR, None)
        with patch.dict(os.environ, env, clear=True):
            with patch("jarvis_foss.tui.app.JarvisApp") as app_class:
                code = main([])
        self.assertEqual(code, 0)
        app_class.return_value.run.assert_called_once()


class ParserTests(unittest.TestCase):
    def test_noise_before_first_prompt_is_dropped(self):
        parser = ShellParser("abc")
        events_ = parser.feed(b"noise\n\x1b]777;abc;/tmp\x07hi\r\n")
        self.assertEqual(events_, [("prompt", "/tmp"), ("line", "hi")])

    def test_marker_split_between_reads(self):
        parser = ShellParser("abc")
        self.assertEqual(parser.feed(b"\x1b]777;ab"), [])
        self.assertEqual(parser.feed(b"c;/a\x07"), [("prompt", "/a")])

    def test_clean_line_keeps_sgr_and_handles_controls(self):
        self.assertEqual(
            clean_line("\x1b[31mred\x1b[0m\r"), "\x1b[31mred\x1b[0m"
        )
        self.assertEqual(clean_line("10%\r100%\r"), "100%")
        self.assertEqual(clean_line("ab\b\bcd"), "cd")
        self.assertEqual(
            clean_line("\x1b[1;31mA\bB\x1b[0m"), "\x1b[1;31mB\x1b[0m"
        )

    def test_clean_line_strips_non_colour_escapes(self):
        raw = (
            "a\x1b[2Jb"
            "\x1b]0;window title\x07c"
            "\x1bP+q6470\x1b\\d"
            "\x1b(B"
        )
        self.assertEqual(clean_line(raw), "abcd")

    def test_alternative_screen_enter_detection(self):
        for sequence in (
            b"\x1b[?1049h",
            b"\x1b[?1047h",
            b"\x1b[?47h",
            b"\x1b[?25;1049;1000h",
        ):
            with self.subTest(sequence=sequence):
                parser = ShellParser("abc")
                self.assertEqual(parser.feed(sequence), [("alt_enter", "")])

    def test_alternative_screen_detection_split_between_reads(self):
        parser = ShellParser("abc")
        self.assertEqual(parser.feed(b"\x1b[?25;10"), [])
        self.assertEqual(parser.feed(b"49;1000h"), [("alt_enter", "")])

    def test_terminal_query_detection_split_between_reads(self):
        parser = ShellParser("abc")
        parser.feed(b"\x1b]777;abc;/tmp\x07")
        self.assertEqual(parser.feed(b"\x1bP+q64"), [])
        events_ = parser.feed(b"70\x1b\\")
        self.assertEqual(events_, [("query", "\x1bP+q6470\x1b\\")])

    def test_watcher_detects_split_alt_leave_and_marker(self):
        watcher = PassthroughWatcher(b"\x1b]777;abc;")
        self.assertIsNone(watcher.feed(b"hello\x1b[?1049"))
        event = watcher.feed(b"lrest")
        self.assertIsNotNone(event)
        kind, _seq, forward_cut, after_cut = event
        self.assertEqual((kind, forward_cut, after_cut), ("leave", 1, 1))

        watcher = PassthroughWatcher(b"\x1b]777;abc;")
        marker = b"\x1b]777;abc;/tmp\x07tail"
        event = watcher.feed(marker)
        self.assertIsNotNone(event)
        kind, seq, forward_cut, after_cut = event
        self.assertEqual(kind, "prompt")
        self.assertEqual(seq, b"\x1b]777;abc;/tmp\x07")
        self.assertEqual(forward_cut, 0)
        self.assertEqual(after_cut, len(marker) - len(b"tail"))


class SgrTests(unittest.TestCase):
    @staticmethod
    def _style_at(text, needle):
        offset = text.plain.index(needle)
        for span in text.spans:
            if span.start <= offset < span.end:
                return span.style
        return None

    def test_sgr_16_256_true_colour_and_styles(self):
        rich_text, _state = sgr_to_rich_text(
            "\x1b[1;31mred\x1b[0m "
            "\x1b[38;5;196m256\x1b[0m "
            "\x1b[38;2;1;2;3mtrue\x1b[0m "
            "\x1b[3;4;7mstyle\x1b[0m"
        )
        self.assertEqual(rich_text.plain, "red 256 true style")
        red = self._style_at(rich_text, "red")
        self.assertEqual(red.color, Color.from_ansi(1))
        self.assertTrue(red.bold)
        c256 = self._style_at(rich_text, "256")
        self.assertEqual(c256.color, Color.from_ansi(196))
        true = self._style_at(rich_text, "true")
        self.assertEqual(true.color, Color.from_rgb(1, 2, 3))
        styled = self._style_at(rich_text, "style")
        self.assertTrue(styled.italic)
        self.assertTrue(styled.underline)
        self.assertTrue(styled.reverse)

    def test_sgr_style_continues_across_lines(self):
        first, state = sgr_to_rich_text("\x1b[32mgreen")
        second, state = sgr_to_rich_text("still", state)
        self.assertEqual(first.plain, "green")
        self.assertEqual(second.plain, "still")
        self.assertEqual(
            self._style_at(first, "green").color, Color.from_ansi(2)
        )
        self.assertEqual(
            self._style_at(second, "still").color, Color.from_ansi(2)
        )

    def test_output_is_never_rich_markup(self):
        rich_text, _state = sgr_to_rich_text("[bold red]literal[/bold red]")
        self.assertEqual(rich_text.plain, "[bold red]literal[/bold red]")
        self.assertIsNone(self._style_at(rich_text, "literal"))


class FakeShell:
    def __init__(self, chunks, fd=9000):
        self.fd = fd
        self._chunks = deque(chunks)
        self.sent = []
        self.sizes = []
        self.running = True

    def read_output(self, size=65536):
        return self._chunks.popleft() if self._chunks else b""

    def send_bytes(self, data):
        self.sent.append(data)

    def resize(self, columns, rows):
        self.sizes.append((columns, rows))


class FakeTerminal:
    def __init__(self, sizes=None, ready_script=None, reads=None):
        self.input_fd = 9001
        self.entered = 0
        self.left = 0
        self.written = []
        self._sizes = list(sizes or [(100, 40)])
        self._ready = deque(ready_script or [])
        self._reads = deque(reads or [])

    def enter(self):
        self.entered += 1

    def leave(self):
        self.left += 1

    def size(self):
        if len(self._sizes) > 1:
            return self._sizes.pop(0)
        return self._sizes[0]

    def write(self, data):
        self.written.append(data)

    def wait(self, fds, timeout):
        if self._ready:
            names = list(self._ready.popleft())
            return [self.input_fd if name == "in" else fds[0] for name in names]
        return []

    def read(self, size):
        return self._reads.popleft() if self._reads else b""


class FakeScreenTerminal:
    """Fake terminal for a real bash PTY; never touches stdin/stdout."""

    def __init__(self):
        self.input_fd = -1
        self.entered = 0
        self.left = 0
        self.written = []

    def enter(self):
        self.entered += 1

    def leave(self):
        self.left += 1

    def size(self):
        return 100, 40

    def write(self, data):
        self.written.append(data)

    def wait(self, fds, timeout):
        real = [fd for fd in fds if fd != self.input_fd]
        try:
            ready, _, _ = select.select(real, [], [], timeout)
        except OSError:
            return []
        return ready

    def read(self, size):
        return b""


class PassthroughTests(unittest.TestCase):
    def test_run_passthrough_forwards_keys_output_and_returns_on_leave(self):
        shell = FakeShell(
            [b"\x1b[?1049hHELLO", b"\x1b[?1049lTAIL"]
        )
        terminal = FakeTerminal(
            sizes=[(120, 40), (132, 43), (132, 43)],
            ready_script=[["in"], ["shell"], ["shell"]],
            reads=[b"abc\x03"],
        )
        leftover = run_passthrough(
            shell, terminal, b"\x1b]777;abc;", initial=b"\x1b]11;?\x07"
        )
        self.assertEqual(leftover, b"TAIL")
        self.assertEqual(shell.sent, [b"abc\x03"])
        self.assertEqual(terminal.entered, 1)
        self.assertEqual(terminal.left, 1)
        written = b"".join(terminal.written)
        self.assertTrue(written.startswith(b"\x1b]11;?\x07"))
        self.assertIn(b"\x1b[?1049hHELLO", written)
        self.assertIn(b"\x1b[?1049l", written)
        self.assertNotIn(b"TAIL", written)
        self.assertIn((120, 40), shell.sizes)
        self.assertIn((132, 43), shell.sizes)

    def test_run_passthrough_exits_on_prompt_marker_and_returns_it(self):
        marker = b"\x1b]777;abc;/tmp\x07"
        shell = FakeShell([b"\x1b[?1049hSCREEN", marker + b"tail"])
        terminal = FakeTerminal(
            ready_script=[["shell"], ["shell"]],
        )
        leftover = run_passthrough(shell, terminal, marker)
        self.assertEqual(leftover, marker + b"tail")
        self.assertEqual(b"".join(terminal.written), b"\x1b[?1049hSCREEN")
        self.assertEqual(terminal.left, 1)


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

    async def test_spinner_is_flush_with_accent_bar_and_input_stays_put(self):
        app = JarvisApp(platform=FakePlatform())
        async with app.run_test(size=(56, 30)) as pilot:
            screen = await open_bash(app, pilot)
            await pilot.pause()
            spinner = screen.query_one("#activity-spinner", ActivitySpinner)
            input_bar = screen.query_one("#input-bar")
            prompt = screen.query_one("#bash-prompt")
            box = screen.query_one(BashInput)
            prompt_region = prompt.region
            box_region = box.region

            await run(pilot, screen, "sleep 30")
            await wait_for(lambda: spinner.display)
            self.assertTrue(spinner.is_animating)
            self.assertEqual(prompt.region, prompt_region)
            self.assertEqual(box.region, box_region)
            # The spinner starts against the left accent bar and its track
            # runs to the right edge of the input box.
            self.assertEqual(
                spinner.region.x, input_bar.content_region.x
            )
            self.assertEqual(spinner.region.x, input_bar.region.x + 1)
            self.assertEqual(spinner.region.x + 1, prompt.region.x)
            self.assertEqual(
                spinner.region.x + spinner.region.width,
                input_bar.region.x + input_bar.region.width,
            )
            self.assertEqual(
                spinner.region.width, input_bar.content_region.width
            )
            await phone_ctrl(app, pilot, "c")
            await wait_for(lambda: not screen._busy)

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

    async def test_alt_screen_suspends_and_returns_to_bash(self):
        app = JarvisApp(platform=FakePlatform())
        fake_terminal = FakeScreenTerminal()
        events_log = []

        @contextmanager
        def fake_suspend():
            events_log.append("suspend")
            yield
            events_log.append("resume")

        async with app.run_test(size=(56, 30)) as pilot:
            screen = await open_bash(app, pilot)
            resized = []
            original_resize = screen._shell.resize

            def record_resize(columns, rows):
                resized.append((columns, rows))
                original_resize(columns, rows)

            screen._shell.resize = record_resize
            with (
                patch.object(
                    screen, "_make_terminal", return_value=fake_terminal
                ),
                patch.object(app, "suspend", fake_suspend),
            ):
                await run(
                    pilot,
                    screen,
                    r"printf '\033[?1049hALTSCREEN\033[?1049l'",
                )
                await wait_for(lambda: not screen._busy)
                self.assertTrue(fake_terminal.written)
                written = b"".join(fake_terminal.written)
                self.assertIn(b"\x1b[?1049hALTSCREEN", written)
                self.assertIn(b"\x1b[?1049l", written)
                self.assertNotIn("ALTSCREEN", program_log(screen))
                self.assertEqual(events_log[:2], ["suspend", "resume"])
                self.assertEqual(fake_terminal.entered, 1)
                self.assertEqual(fake_terminal.left, 1)
                self.assertIn((100, 40), resized)
                self.assertEqual(resized[-1], (54, 22))
                self.assertTrue(screen.query_one(BashInput).has_focus)
                await run(pilot, screen, "echo back")
                await wait_for(lambda: "back" in log(screen))

    async def test_query_before_alt_screen_is_forwarded_not_logged(self):
        app = JarvisApp(platform=FakePlatform())
        fake_terminal = FakeScreenTerminal()

        @contextmanager
        def fake_suspend():
            yield

        async with app.run_test(size=(80, 30)) as pilot:
            screen = await open_bash(app, pilot)
            with (
                patch.object(
                    screen, "_make_terminal", return_value=fake_terminal
                ),
                patch.object(app, "suspend", fake_suspend),
            ):
                await run(
                    pilot,
                    screen,
                    r"printf '\033P+q6470\033\\\033]11;?\007"
                    r"\033[?1049hSCREEN\033[?1049l'",
                )
                await wait_for(lambda: not screen._busy)
            written = b"".join(fake_terminal.written)
            self.assertIn(b"\x1bP+q6470\x1b\\", written)
            self.assertIn(b"\x1b]11;?\x07", written)
            self.assertIn(b"\x1b[?1049hSCREEN", written)
            text = program_log(screen)
            self.assertNotIn("+q6470", text)
            self.assertNotIn("SCREEN", text)

    async def test_query_followed_by_normal_output_is_logged_with_colour(self):
        app = JarvisApp(platform=FakePlatform())
        fake_terminal = FakeScreenTerminal()

        @contextmanager
        def fake_suspend():
            yield

        async with app.run_test(size=(56, 30)) as pilot:
            screen = await open_bash(app, pilot)
            with (
                patch.object(
                    screen, "_make_terminal", return_value=fake_terminal
                ),
                patch.object(app, "suspend", fake_suspend),
            ):
                await run(
                    pilot,
                    screen,
                    r"printf '\033[6n';"
                    r" printf '\033[31mhello\033[0m\n'",
                )
                await wait_for(
                    lambda: "hello" in program_log(screen).splitlines()
                )
                await wait_for(lambda: not screen._busy)
            written = b"".join(fake_terminal.written)
            self.assertIn(b"\x1b[6n", written)
            self.assertNotIn("6n", program_log(screen))
            hello_line = next(
                line
                for line in program_lines(screen)
                if line.text.strip() == "hello"
            )
            self.assertTrue(
                any(
                    segment.style is not None
                    and segment.style.color == Color.from_ansi(1)
                    for segment in hello_line._segments
                    if "hello" in segment.text
                )
            )

    async def test_bash_env_var_is_set_for_shell_and_nested_shell_only(self):
        before = os.environ.get(BASH_ENV_VAR)
        app = JarvisApp(platform=FakePlatform())
        async with app.run_test(size=(56, 30)) as pilot:
            screen = await open_bash(app, pilot)
            self.assertEqual(os.environ.get(BASH_ENV_VAR), before)
            name = BASH_ENV_VAR
            await run(
                pilot,
                screen,
                f'echo "${name}"; '
                f'bash -c \'echo "nested=${name}"\'',
            )
            await wait_for(
                lambda: "nested=1" in program_log(screen)
            )
            self.assertEqual(os.environ.get(BASH_ENV_VAR), before)

    async def test_app_still_runs_when_bash_env_var_is_set(self):
        with patch.dict(os.environ, {BASH_ENV_VAR: "1"}):
            app = JarvisApp(platform=FakePlatform())
            async with app.run_test(size=(56, 30)) as pilot:
                screen = await open_bash(app, pilot)
                self.assertIsInstance(screen, BashScreen)

    async def test_term_and_ls_alias(self):
        app = JarvisApp(platform=FakePlatform())
        async with app.run_test(size=(56, 30)) as pilot:
            screen = await open_bash(app, pilot)
            await run(pilot, screen, 'printf "%s|" "$TERM"; alias ls')
            await wait_for(
                lambda: "alias ls=" in log(screen) and "|" in log(screen)
            )
            text = log(screen)
            self.assertNotIn("dumb", text)
            self.assertIn("--color=auto", text)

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
