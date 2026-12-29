"""The /bash screen: a real shell with the same look as normal mode."""

from __future__ import annotations

import asyncio
import os
from time import monotonic

from textual import events
from textual.binding import Binding
from textual.containers import Container, Horizontal
from textual.screen import Screen
from textual.widgets import Input, Label, Static

from jarvis_foss.platforms.shell import ShellSession
from jarvis_foss.tui.widgets import ActivitySpinner, OutputLog

PROMPT = "bash-shell ❯❯❯ "
HINTS = "^C Stop  |  ^D Home  |  ^Q Quit"
TICK_SECONDS = 0.05
IDLE_TICKS_BEFORE_PARTIAL = 3
#: Stop reading (which pauses the program) once this much is waiting.
READ_LIMIT = 32768
#: Most lines drawn per tick; older ones are skipped so the UI never freezes.
LINES_PER_TICK = 200
FORCE_KILL_WINDOW = 1.0


class BashInput(Input):
    """Input for the shell line."""

    BINDINGS = [
        Binding("up", "screen.history(-1)", show=False),
        Binding("down", "screen.history(1)", show=False),
    ]

    def _on_key(self, event: events.Key) -> None:
        # Some Android keyboards send Ctrl+letter *with* the letter, and
        # Input would type it. Drop the letter so shortcuts work. Input's
        # own key handler runs after this one.
        if event.key.startswith("ctrl+"):
            event.character = None


class BashScreen(Screen):
    """Top bar with the directory, output, and a fixed three-row input box."""

    BINDINGS = [
        Binding("ctrl+c", "interrupt", "Stop", priority=True),
        Binding("ctrl+d", "leave", "Home", priority=True),
        Binding("ctrl+q", "app.quit", "Quit", priority=True),
    ]

    DEFAULT_CSS = """
    BashScreen #bash-cwd {
        height: 1;
        width: 100%;
        background: #161b22;
        border-left: thick #2DD4BF;
        padding: 0 1;
        margin-bottom: 1;
    }
    BashScreen #bash-row {
        height: 1;
        width: 100%;
        margin-top: 1;
    }
    BashScreen #bash-prompt {
        width: auto;
        height: 1;
        color: #22D3EE;
    }
    BashScreen #bash-input {
        width: 1fr;
        height: 1;
        border: none;
        padding: 0;
        background: #161b22;
        color: #e8eaee;
    }
    BashScreen #bash-input:focus {
        border: none;
    }
    """

    def __init__(self, history: list[str], spinner_speed: int) -> None:
        super().__init__()
        self._history = history  # memory only, shared between visits
        self._history_at = len(history)
        self._draft = ""
        self._spinner_speed = spinner_speed
        self._shell: ShellSession | None = None
        self._pending = bytearray()
        self._reading = False
        self._eof = False
        self._busy = False
        self._more = False
        self._idle_ticks = 0
        self._last_interrupt = 0.0
        self._cwd = os.getcwd()
        self._left = False

    def compose(self):
        yield Static("", id="bash-cwd", markup=False)
        yield OutputLog(id="output", max_lines=2000)
        yield Container(
            Horizontal(
                Static(PROMPT, id="bash-prompt", markup=False),
                BashInput(id="bash-input", select_on_focus=False),
                id="bash-row",
            ),
            ActivitySpinner(
                speed_level=self._spinner_speed, id="activity-spinner"
            ),
            id="input-bar",
        )
        yield Label(HINTS, id="key-hints")

    def on_mount(self) -> None:
        self._show_cwd()
        self.query_one(BashInput).focus()
        try:
            self._shell = ShellSession(columns=max(20, self.app.size.width - 2))
        except OSError as error:
            self._write(f"Could not start bash: {error}", "error")
            return
        self._start_reading()
        self.set_interval(TICK_SECONDS, self._tick)

    def on_unmount(self) -> None:
        self._close_shell()

    def on_resize(self, event: events.Resize) -> None:
        self._show_cwd()
        if self._shell is not None:
            self._shell.resize(
                max(20, event.size.width - 2), max(5, event.size.height - 8)
            )

    # -- reading ---------------------------------------------------------

    def _start_reading(self) -> None:
        if self._shell is None or self._reading or self._eof:
            return
        asyncio.get_running_loop().add_reader(self._shell.fd, self._read)
        self._reading = True

    def _stop_reading(self) -> None:
        if self._shell is not None and self._reading:
            asyncio.get_running_loop().remove_reader(self._shell.fd)
            self._reading = False

    def _read(self) -> None:
        if self._shell is None:
            return
        try:
            data = os.read(self._shell.fd, 4096)
        except BlockingIOError:
            return
        except OSError:
            data = b""
        if not data:
            self._stop_reading()
            self._eof = True
            return
        self._pending += data
        if len(self._pending) >= READ_LIMIT:
            self._stop_reading()

    def _tick(self) -> None:
        shell = self._shell
        if shell is None:
            return
        data = bytes(self._pending)
        self._pending.clear()
        self._start_reading()

        lines: list[str] = []
        for kind, text in shell.parser.feed(data):
            if kind == "line":
                lines.append(text)
                continue
            self._write_lines(lines)
            lines = []
            if kind == "prompt":
                self._on_prompt(text)
            else:
                self._more = True
                self._finish_busy()

        if data:
            self._idle_ticks = 0
        else:
            self._idle_ticks += 1
            if self._idle_ticks >= IDLE_TICKS_BEFORE_PARTIAL:
                partial = shell.parser.flush_partial()
                if partial:
                    lines.append(partial)
        self._write_lines(lines)
        self.query_one(BashInput).password = self._busy and shell.hides_input()

        if not data and (self._eof or not shell.running):
            if shell.parser.ready:
                self.action_leave()
            else:
                self._write("bash did not start. Press Ctrl+D.", "error")
                self._close_shell()

    # -- output ----------------------------------------------------------

    def _write(self, text: str, style: str | None = None) -> None:
        output = self.query_one(OutputLog)
        output.write_line(text, style=style)
        output.scroll_end(animate=False)

    def _write_lines(self, lines: list[str]) -> None:
        if not lines:
            return
        skipped = len(lines) - LINES_PER_TICK
        if skipped > 0:
            lines = lines[-LINES_PER_TICK:]
            lines.insert(0, f"... {skipped} lines skipped ...")
        self._write("\n".join(lines))

    def _show_cwd(self) -> None:
        home = os.path.expanduser("~")
        path = self._cwd
        if path == home or path.startswith(home + os.sep):
            path = "~" + path[len(home) :]
        room = max(10, self.app.size.width - 4)
        if len(path) > room:
            path = "…" + path[-(room - 1) :]
        self.query_one("#bash-cwd", Static).update(path)

    def _finish_busy(self) -> None:
        if self._busy:
            self._busy = False
            self.query_one(ActivitySpinner).remove_command()

    def _on_prompt(self, cwd: str) -> None:
        self._cwd = cwd
        self._show_cwd()
        self._more = False
        if self._busy:
            self._write("")
        self._finish_busy()

    # -- input -----------------------------------------------------------

    def on_input_submitted(self, event: Input.Submitted) -> None:
        line = event.value
        event.input.value = ""
        shell = self._shell
        if shell is None or not shell.parser.ready:
            event.input.value = line  # still starting: keep what was typed
            return
        if self._busy:
            # Input for the running program. The terminal echoes it itself,
            # except for passwords, which are never shown or remembered.
            shell.send_line(line)
            return
        if line.strip() and not self._more:
            if not self._history or self._history[-1] != line:
                self._history.append(line)
        self._history_at = len(self._history)
        if line.strip() == "clear" and not self._more:
            self.query_one(OutputLog).clear()
            return
        if line.strip() or self._more:
            self._write(f"> {line}")
        self._busy = True
        self.query_one(ActivitySpinner).add_command()
        shell.send_line(line)

    def action_history(self, step: int) -> None:
        if self._busy:
            return
        target = self._history_at + step
        if not 0 <= target <= len(self._history):
            return
        box = self.query_one(BashInput)
        if self._history_at == len(self._history):
            self._draft = box.value
        self._history_at = target
        box.value = (
            self._draft
            if target == len(self._history)
            else self._history[target]
        )
        box.cursor_position = len(box.value)

    # -- keys ------------------------------------------------------------

    def action_interrupt(self) -> None:
        shell = self._shell
        if shell is None:
            return
        now = monotonic()
        if now - self._last_interrupt < FORCE_KILL_WINDOW:
            # Twice quickly: for programs that ignore Ctrl+C, such as vim.
            shell.kill_foreground()
        self._last_interrupt = now
        shell.interrupt()
        self.query_one(BashInput).value = ""

    def _close_shell(self) -> None:
        if self._shell is not None:
            self._stop_reading()
            self._shell.close()
            self._shell = None

    def action_leave(self) -> None:
        if self._left:
            return
        self._left = True
        self._close_shell()
        self.app.pop_screen()
