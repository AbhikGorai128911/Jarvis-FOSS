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
import re
import secrets
import shutil
import signal
import struct
import subprocess
import sys
import termios

# Runs in the child: make the PTY the controlling terminal, then become bash.
# Without a controlling terminal Ctrl+C cannot interrupt anything.
_LAUNCHER = (
    "import fcntl, os, sys, termios\n"
    "fcntl.ioctl(0, termios.TIOCSCTTY, 0)\n"
    "os.execv(sys.argv[1], ['bash', '--noprofile', '--norc',"
    " '--noediting', '-i'])\n"
)

_ESCAPE = re.compile(
    r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)"  # OSC
    r"|\x1b\[[0-?]*[ -/]*[@-~]"  # CSI
    r"|\x1b[()][0-9A-Za-z]"  # charset
    r"|\x1b[^\[\]()]"  # two-character escapes
)
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")

#: Longest line kept while waiting for its newline.
MAX_LINE = 4000


def clean_line(text: str) -> str:
    """Return a terminal line as plain text."""
    text = _ESCAPE.sub("", text).rstrip("\r")
    # A carriage return redraws the line (progress bars): keep the last draw.
    text = text.rsplit("\r", 1)[-1]
    while "\b" in text:
        text, count = re.subn(r"[^\b]\b", "", text)
        if not count:
            break
    return _CONTROL.sub("", text.expandtabs(8))


class ShellParser:
    """Turn raw PTY bytes into ``(kind, text)`` events.

    Kinds: ``line`` (output), ``prompt`` (text is the directory) and
    ``more`` (bash wants the rest of an unfinished command). Everything
    before the first prompt is start-up noise and is dropped.
    """

    def __init__(self, nonce: str) -> None:
        self._start = f"\x1b]777;{nonce};"
        self._decoder = codecs.getincrementaldecoder("utf-8")("replace")
        self._buffer = ""
        self.ready = False

    def feed(self, data: bytes) -> list[tuple[str, str]]:
        self._buffer += self._decoder.decode(data)
        events: list[tuple[str, str]] = []
        while True:
            mark = self._buffer.find(self._start)
            end = self._buffer.find("\x07", mark) if mark >= 0 else -1
            newline = self._buffer.find("\n")
            if newline >= 0 and (mark < 0 or newline < mark):
                self._line(events, self._buffer[:newline])
                self._buffer = self._buffer[newline + 1 :]
                continue
            if end < 0:
                break
            if mark:
                self._line(events, self._buffer[:mark])
            payload = self._buffer[mark + len(self._start) : end]
            self._buffer = self._buffer[end + 1 :]
            if payload == "more":
                events.append(("more", ""))
            else:
                self.ready = True
                events.append(("prompt", payload))
        if len(self._buffer) > MAX_LINE and self._start not in self._buffer:
            self._line(events, self._buffer)
            self._buffer = ""
        return events

    def _line(self, events: list[tuple[str, str]], raw: str) -> None:
        if self.ready:
            events.append(("line", clean_line(raw)))

    def flush_partial(self) -> str | None:
        """Take a line that has no newline yet, such as a y/n question."""
        if not self.ready or "\x1b" in self._buffer:
            return None
        text, self._buffer = clean_line(self._buffer), ""
        return text or None


class ShellSession:
    """A running bash. All reads and writes are non-blocking."""

    def __init__(self, columns: int = 80, rows: int = 24) -> None:
        bash = shutil.which("bash")
        if bash is None:
            raise OSError("bash was not found")
        nonce = secrets.token_hex(8)
        self.parser = ShellParser(nonce)
        master, slave = os.openpty()
        try:
            attributes = termios.tcgetattr(slave)
            attributes[3] &= ~termios.ECHO
            termios.tcsetattr(slave, termios.TCSANOW, attributes)
            env = dict(
                os.environ,
                TERM="dumb",
                PAGER="cat",
                GIT_PAGER="cat",
                MANPAGER="cat",
                PYTHON_BASIC_REPL="1",  # no warning on a dumb terminal
            )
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
        if self._closed:
            return
        data = text.encode("utf-8", "replace")
        try:
            while data:
                data = data[os.write(self.fd, data) :]
        except OSError:
            pass  # Full or gone: never block or crash the app.

    def send_line(self, text: str) -> None:
        self._write(text + "\n")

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
