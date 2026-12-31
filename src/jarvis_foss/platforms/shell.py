"""One persistent bash on a PTY, used by the /bash screen.

Nothing here logs or stores what is typed or printed.

Bash reports back through hidden markers: before every prompt it sends the
current directory, and for an unfinished line (open quote and so on) it
sends a "more" marker. Terminal echo is off at the bash prompt and on while
a command runs, so programs that hide passwords keep working.
"""

from __future__ import annotations

import codecs
import fcntl
import os
import secrets
import select
import shutil
import signal
import struct
import subprocess
import sys
import termios
import tty

from jarvis_foss.platforms.ansi import (
    clean_line,
    is_alt_mode,
    is_sgr,
    is_terminal_query,
    read_escape,
)

# Runs in the child: make the PTY the controlling terminal, then become bash.
# Without a controlling terminal Ctrl+C cannot interrupt anything.
_LAUNCHER = (
    "import fcntl, os, sys, termios\n"
    "fcntl.ioctl(0, termios.TIOCSCTTY, 0)\n"
    "os.execv(sys.argv[1], ['bash', '--noprofile', '--norc',"
    " '--noediting', '-i'])\n"
)

#: Longest line kept while waiting for its newline.
MAX_LINE = 4000

#: Set only in the `/bash` shell's environment so `jarvis` refuses to nest.
BASH_ENV_VAR = "JARVIS_FOSS_IN_BASH"


class ShellParser:
    """Turn raw PTY bytes into ``(kind, text)`` events.

    Kinds: ``line`` (output), ``prompt`` (text is the directory), ``more``
    (bash wants the rest of an unfinished command), ``alt_enter`` and
    ``query`` (the caller should switch to pass-through). Everything before
    the first prompt is start-up noise and is dropped.
    """

    def __init__(self, nonce: str) -> None:
        self._marker_prefix = f"\x1b]777;{nonce};"
        self._decoder = codecs.getincrementaldecoder("utf-8")("replace")
        self._pending = ""
        self._line = ""
        self._paused = False
        self.ready = False

    def feed(
        self, data: bytes, queries: bool = True
    ) -> list[tuple[str, str]]:
        if self._paused:
            return []
        text = self._pending + self._decoder.decode(data)
        self._pending = ""
        events: list[tuple[str, str]] = []
        index = 0
        length = len(text)
        while index < length and not self._paused:
            if text[index] == "\x1b":
                result = read_escape(text, index)
                if result is None:
                    self._pending = text[index:]
                    break
                sequence, end = result
                self._escape(sequence, events, queries=queries)
                index = end
                continue
            next_escape = text.find("\x1b", index)
            if next_escape < 0:
                next_escape = length
            self._text(text[index:next_escape], events)
            index = next_escape
        if self._paused:
            self._pending = ""
        elif len(self._line) > MAX_LINE and self._marker_prefix not in self._line:
            self._emit_line(events)
        return events

    def _text(self, chunk: str, events: list[tuple[str, str]]) -> None:
        start = 0
        while True:
            newline = chunk.find("\n", start)
            if newline < 0:
                self._line += chunk[start:]
                break
            self._line += chunk[start:newline]
            self._emit_line(events)
            start = newline + 1

    def _emit_line(self, events: list[tuple[str, str]]) -> None:
        raw, self._line = self._line, ""
        if self.ready:
            events.append(("line", clean_line(raw)))

    def _escape(
        self,
        sequence: str,
        events: list[tuple[str, str]],
        queries: bool = True,
    ) -> None:
        if sequence.startswith(self._marker_prefix):
            payload = sequence[len(self._marker_prefix) :]
            if payload.endswith("\x07"):
                payload = payload[:-1]
            elif payload.endswith("\x1b\\"):
                payload = payload[:-2]
            if self._line:
                self._emit_line(events)
            if payload == "more":
                events.append(("more", ""))
            else:
                self.ready = True
                events.append(("prompt", payload))
            return
        if is_alt_mode(sequence, entering=True):
            self._line = ""
            self._paused = True
            events.append(("alt_enter", ""))
            return
        if is_alt_mode(sequence, entering=False):
            return
        if is_terminal_query(sequence):
            if queries and self.ready:
                self._line = ""
                self._paused = True
                events.append(("query", sequence))
            return
        if is_sgr(sequence):
            self._line += sequence

    def resume(self) -> None:
        """Continue normal parsing after pass-through (or a query event)."""
        self._paused = False
        self._line = ""
        self._pending = ""
        self._decoder.reset()

    def flush_partial(self) -> str | None:
        """Take a line that has no newline yet, such as a y/n question."""
        if not self.ready or self._paused or self._pending or not self._line:
            return None
        raw, self._line = self._line, ""
        text = clean_line(raw)
        return text or None


class PassthroughWatcher:
    """Watch raw pass-through output for leaving alt screen or a prompt."""

    def __init__(
        self,
        marker_prefix: bytes,
        capture: bytearray | None = None,
        capture_skip: int = 0,
    ) -> None:
        self._marker_prefix = marker_prefix.decode("latin-1")
        self._buffer = ""
        self._capture = capture
        self._capturing = capture is not None
        self._capture_skip = max(0, capture_skip)
        self._capture_start = self._capture_skip
        self._remaining_skip = self._capture_skip
        self._total = 0

    def _capture_before(self, global_start: int) -> None:
        if not self._capturing:
            return
        assert self._capture is not None
        cut = global_start - self._capture_start
        if cut <= 0:
            self._capture.clear()
        elif cut < len(self._capture):
            del self._capture[cut:]
        self._capturing = False

    def feed(
        self, data: bytes
    ) -> tuple[str, bytes, int, int] | None:
        """Return ``(kind, sequence, forward_cut, after_cut)`` or None.

        ``forward_cut`` is how many bytes of ``data`` should be written to
        the real terminal; ``after_cut`` is where leftover parser input
        starts in ``data``.
        """
        previous = len(self._buffer)
        if self._capturing:
            assert self._capture is not None
            skip = min(self._remaining_skip, len(data))
            self._remaining_skip -= skip
            if skip < len(data):
                self._capture.extend(data[skip:])
        self._total += len(data)
        self._buffer += data.decode("latin-1")
        position = 0
        while True:
            index = self._buffer.find("\x1b", position)
            if index < 0:
                self._buffer = ""
                return None
            result = read_escape(self._buffer, index)
            if result is None:
                self._buffer = self._buffer[index:]
                return None
            sequence, end = result
            if self._capturing:
                global_start = (
                    self._total - len(self._buffer) + index
                )
                if (
                    sequence.startswith(self._marker_prefix)
                    or is_alt_mode(sequence, entering=True)
                    or is_alt_mode(sequence, entering=False)
                ):
                    self._capture_before(global_start)
            if sequence.startswith(self._marker_prefix):
                start_current = max(0, min(len(data), index - previous))
                end_current = max(0, min(len(data), end - previous))
                self._buffer = ""
                return (
                    "prompt",
                    sequence.encode("latin-1"),
                    start_current,
                    end_current,
                )
            if is_alt_mode(sequence, entering=False):
                end_current = max(0, min(len(data), end - previous))
                self._buffer = ""
                return ("leave", b"", end_current, end_current)
            position = end


class Terminal:
    """The real terminal while Textual is suspended (faked in tests)."""

    def __init__(
        self, input_fd: int | None = None, output_fd: int | None = None
    ) -> None:
        self.input_fd = (
            input_fd if input_fd is not None else sys.__stdin__.fileno()
        )
        self.output_fd = (
            output_fd if output_fd is not None else sys.__stdout__.fileno()
        )
        self._saved_mode: list | None = None

    def enter(self) -> None:
        try:
            self._saved_mode = termios.tcgetattr(self.input_fd)
            tty.setraw(self.input_fd)
        except (OSError, termios.error):
            self._saved_mode = None

    def leave(self) -> None:
        if self._saved_mode is None:
            return
        try:
            termios.tcsetattr(
                self.input_fd, termios.TCSADRAIN, self._saved_mode
            )
        except (OSError, termios.error):
            pass
        self._saved_mode = None

    def size(self) -> tuple[int, int]:
        for fd in (self.output_fd, self.input_fd):
            try:
                size = os.get_terminal_size(fd)
                return max(1, size.columns), max(1, size.lines)
            except OSError:
                continue
        return 80, 24

    def read(self, size: int) -> bytes:
        return os.read(self.input_fd, size)

    def write(self, data: bytes) -> None:
        view = memoryview(data)
        while view:
            try:
                written = os.write(self.output_fd, view)
            except OSError:
                return
            if written <= 0:
                return
            view = view[written:]

    def wait(self, fds: list[int], timeout: float) -> list[int]:
        try:
            ready, _, _ = select.select(fds, [], [], timeout)
        except (OSError, ValueError):
            return []
        return ready


def run_passthrough(
    shell: ShellSession,
    terminal: Terminal,
    marker_prefix: bytes,
    initial: bytes = b"",
    capture: bytearray | None = None,
    capture_skip: int = 0,
) -> bytes:
    """Suspend normal output and pass bytes between terminal and PTY.

    Returns any leftover bytes after the exit sequence or prompt marker so
    the normal parser can process them. When ``capture`` is given, bytes
    before alternate-screen entry are copied there for normal logging.
    """
    watcher = PassthroughWatcher(
        marker_prefix, capture=capture, capture_skip=capture_skip
    )
    try:
        terminal.enter()
        columns, rows = terminal.size()
        last_size = (columns, rows)
        shell.resize(columns, rows)

        def forward(data: bytes) -> tuple[bool, bytes]:
            event = watcher.feed(data)
            if event is None:
                terminal.write(data)
                return False, b""
            kind, sequence, forward_cut, after_cut = event
            if forward_cut:
                terminal.write(data[:forward_cut])
            if kind == "prompt":
                return True, sequence + data[after_cut:]
            return True, data[after_cut:]

        if initial:
            done, leftover = forward(initial)
            if done:
                return leftover

        while True:
            columns, rows = terminal.size()
            if (columns, rows) != last_size:
                last_size = (columns, rows)
                shell.resize(columns, rows)
            ready = terminal.wait([shell.fd, terminal.input_fd], 0.05)
            if shell.fd in ready:
                try:
                    data = shell.read_output(65536)
                except BlockingIOError:
                    data = None
                except OSError:
                    data = b""
                if data is None:
                    pass
                elif not data:
                    return b""
                else:
                    done, leftover = forward(data)
                    if done:
                        return leftover
            if terminal.input_fd in ready:
                try:
                    data = terminal.read(4096)
                except BlockingIOError:
                    data = b""
                except OSError:
                    data = b""
                if data:
                    shell.send_bytes(data)
            if not shell.running and not ready:
                return b""
    finally:
        terminal.leave()


class ShellSession:
    """A running bash. All reads and writes are non-blocking."""

    def __init__(self, columns: int = 80, rows: int = 24) -> None:
        bash = shutil.which("bash")
        if bash is None:
            raise OSError("bash was not found")
        nonce = secrets.token_hex(8)
        self.nonce = nonce
        self.marker_prefix = f"\x1b]777;{nonce};".encode("utf-8")
        self.parser = ShellParser(nonce)
        master, slave = os.openpty()
        try:
            attributes = termios.tcgetattr(slave)
            attributes[3] &= ~termios.ECHO
            termios.tcsetattr(slave, termios.TCSANOW, attributes)
            term = os.environ.get("TERM", "")
            if not term or term == "dumb":
                term = "xterm-256color"
            env = dict(
                os.environ,
                TERM=term,
                PAGER="cat",
                GIT_PAGER="cat",
                MANPAGER="cat",
            )
            env[BASH_ENV_VAR] = "1"
            self._process = subprocess.Popen(
                [sys.executable, "-c", _LAUNCHER, bash],
                stdin=slave,
                stdout=slave,
                stderr=slave,
                env=env,
                start_new_session=True,
                close_fds=True,
            )
        except BaseException:
            os.close(master)
            raise
        finally:
            os.close(slave)
        self.fd: int = master
        self._closed = False
        os.set_blocking(master, False)
        self.resize(columns, rows)
        marker = f"\\033]777;{nonce};"
        self._write(
            "unset HISTFILE; PS1=; "
            "alias ls='ls --color=auto'; "
            f"PS2='\\e]777;{nonce};more\\a'; "
            "PS0='$(stty echo)'; "
            "PROMPT_COMMAND='stty sane -echo; "
            f'printf "{marker}%s\\007" "$PWD"\'\n'
        )

    @property
    def pid(self) -> int:
        return self._process.pid

    @property
    def running(self) -> bool:
        return not self._closed and self._process.poll() is None

    def _write(self, text: str) -> None:
        self.send_bytes(text.encode("utf-8", "replace"))

    def send_bytes(self, data: bytes) -> None:
        if self._closed:
            return
        try:
            while data:
                data = data[os.write(self.fd, data) :]
        except OSError:
            pass  # Full or gone: never block or crash the app.

    def send_line(self, text: str) -> None:
        self._write(text + "\n")

    def read_output(self, size: int = 65536) -> bytes:
        return os.read(self.fd, size)

    def interrupt(self) -> None:
        """Send Ctrl+C to whatever is in the foreground."""
        self._write("\x03")

    def _foreground_group(self) -> int | None:
        try:
            return os.tcgetpgrp(self.fd)
        except OSError:
            return None

    def kill_foreground(self) -> None:
        """Force-stop a program that ignores Ctrl+C. Bash itself survives."""
        group = self._foreground_group()
        if group and group != self.pid:
            try:
                os.killpg(group, signal.SIGKILL)
            except OSError:
                pass

    def hides_input(self) -> bool:
        """True while a program is asking for a password."""
        try:
            flags = termios.tcgetattr(self.fd)[3]
        except (OSError, termios.error):
            return False
        return bool(flags & termios.ICANON) and not flags & termios.ECHO

    def resize(self, columns: int, rows: int) -> None:
        if self._closed:
            return
        size = struct.pack("HHHH", max(1, rows), max(1, columns), 0, 0)
        try:
            fcntl.ioctl(self.fd, termios.TIOCSWINSZ, size)
        except OSError:
            pass

    def close(self) -> None:
        """Kill bash and its foreground program, then reap bash."""
        if self._closed:
            return
        self.kill_foreground()
        self._closed = True
        try:
            os.close(self.fd)
        except OSError:
            pass
        try:
            os.killpg(self.pid, signal.SIGKILL)
        except OSError:
            pass
        try:
            self._process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            pass
