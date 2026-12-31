"""Terminal escape parsing and SGR styling.

Pure standard-library helpers shared by the PTY parser and the TUI.  SGR
(colour/style) codes are kept and applied; every other escape sequence is
recognised so it can be stripped or inspected without leaking its payload
into command output.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

#: DEC private modes that switch a program to the alternate screen.
ALT_SCREEN_MODES = frozenset({47, 1047, 1049})

#: A colour is an ANSI palette number (0..255), an RGB triple, or default.
ColorSpec = int | tuple[int, int, int] | None


@dataclass(frozen=True)
class SgrState:
    """The visual state selected by SGR sequences."""

    fg: ColorSpec = None
    bg: ColorSpec = None
    bold: bool = False
    dim: bool = False
    italic: bool = False
    underline: bool = False
    blink: bool = False
    reverse: bool = False
    conceal: bool = False
    strike: bool = False

    def is_default(self) -> bool:
        return self == SgrState()


def _apply_simple(state: SgrState, code: int) -> SgrState:
    if code == 0:
        return SgrState()
    if code == 1:
        return replace(state, bold=True)
    if code == 2:
        return replace(state, dim=True)
    if code == 3:
        return replace(state, italic=True)
    if code in (4, 21):
        return replace(state, underline=True)
    if code in (5, 6):
        return replace(state, blink=True)
    if code == 7:
        return replace(state, reverse=True)
    if code == 8:
        return replace(state, conceal=True)
    if code == 9:
        return replace(state, strike=True)
    if code == 22:
        return replace(state, bold=False, dim=False)
    if code == 23:
        return replace(state, italic=False)
    if code == 24:
        return replace(state, underline=False)
    if code == 25:
        return replace(state, blink=False)
    if code == 27:
        return replace(state, reverse=False)
    if code == 28:
        return replace(state, conceal=False)
    if code == 29:
        return replace(state, strike=False)
    if 30 <= code <= 37:
        return replace(state, fg=code - 30)
    if code == 39:
        return replace(state, fg=None)
    if 40 <= code <= 47:
        return replace(state, bg=code - 40)
    if code == 49:
        return replace(state, bg=None)
    if 90 <= code <= 97:
        return replace(state, fg=code - 90 + 8)
    if 100 <= code <= 107:
        return replace(state, bg=code - 100 + 8)
    return state


def _colon_color(parts: list[str]) -> ColorSpec:
    if len(parts) < 3:
        return None
    mode = parts[1]
    if mode == "5":
        try:
            return int(parts[2])
        except ValueError:
            return None
    if mode == "2":
        numbers: list[int] = []
        for part in parts[2:]:
            if not part:
                continue
            try:
                numbers.append(int(part))
            except ValueError:
                return None
        if len(numbers) >= 3:
            red, green, blue = numbers[-3:]
            return (red, green, blue)
    return None


def apply_sgr(state: SgrState, params: str) -> SgrState:
    """Apply one SGR parameter string (the part between ``ESC[`` and ``m``)."""
    if not params:
        return SgrState()
    tokens = params.split(";")
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if ":" in token:
            parts = token.split(":")
            try:
                code = int(parts[0]) if parts[0] else 0
            except ValueError:
                index += 1
                continue
            if code in (38, 48):
                color = _colon_color(parts)
                if color is not None:
                    if code == 38:
                        state = replace(state, fg=color)
                    else:
                        state = replace(state, bg=color)
                index += 1
                continue
            if code == 4:
                state = replace(state, underline=True)
                index += 1
                continue
            state = _apply_simple(state, code)
            index += 1
            continue

        try:
            code = int(token) if token else 0
        except ValueError:
            index += 1
            continue

        if code in (38, 48) and index + 1 < len(tokens):
            mode = tokens[index + 1]
            if mode == "5" and index + 2 < len(tokens):
                try:
                    color: ColorSpec = int(tokens[index + 2])
                except ValueError:
                    index += 1
                    continue
                state = replace(
                    state, **({"fg": color} if code == 38 else {"bg": color})
                )
                index += 3
                continue
            if mode == "2" and index + 4 < len(tokens):
                try:
                    color = (
                        int(tokens[index + 2]),
                        int(tokens[index + 3]),
                        int(tokens[index + 4]),
                    )
                except ValueError:
                    index += 1
                    continue
                state = replace(
                    state, **({"fg": color} if code == 38 else {"bg": color})
                )
                index += 5
                continue
        state = _apply_simple(state, code)
        index += 1
    return state


def read_escape(text: str, index: int) -> tuple[str, int] | None:
    """Read one complete escape sequence starting at ``index``.

    Returns ``(sequence, end_index)`` or ``None`` when the sequence has not
    arrived completely yet.
    """
    if index >= len(text) or text[index] != "\x1b":
        return None
    if index + 1 >= len(text):
        return None
    next_char = text[index + 1]

    if next_char == "[":
        position = index + 2
        while position < len(text) and 0x30 <= ord(text[position]) <= 0x3F:
            position += 1
        while position < len(text) and 0x20 <= ord(text[position]) <= 0x2F:
            position += 1
        if position >= len(text):
            return None
        code = ord(text[position])
        if 0x40 <= code <= 0x7E:
            return text[index : position + 1], position + 1
        return text[index:position] or text[index : index + 2], position

    if next_char == "]":
        position = index + 2
        while position < len(text):
            char = text[position]
            if char == "\x07":
                return text[index : position + 1], position + 1
            if char == "\x1b":
                if position + 1 >= len(text):
                    return None
                if text[position + 1] == "\\":
                    return text[index : position + 2], position + 2
            position += 1
        return None

    if next_char in "P^_X":
        position = index + 2
        while position < len(text):
            char = text[position]
            if char == "\x07":
                return text[index : position + 1], position + 1
            if char == "\x1b":
                if position + 1 >= len(text):
                    return None
                if text[position + 1] == "\\":
                    return text[index : position + 2], position + 2
            position += 1
        return None

    if 0x20 <= ord(next_char) <= 0x2F:
        position = index + 1
        while position < len(text) and 0x20 <= ord(text[position]) <= 0x2F:
            position += 1
        if position >= len(text):
            return None
        code = ord(text[position])
        if 0x30 <= code <= 0x7E:
            return text[index : position + 1], position + 1
        return text[index:position] or text[index : index + 2], position

    return text[index : index + 2], index + 2


def is_sgr(sequence: str) -> bool:
    """True for a Select Graphic Rendition CSI sequence."""
    if not (sequence.startswith("\x1b[") and sequence.endswith("m")):
        return False
    body = sequence[2:-1]
    return all(char in "0123456789;:" for char in body)


def is_alt_mode(sequence: str, entering: bool) -> bool:
    """True when a CSI sequence enters or leaves the alternate screen."""
    final = "h" if entering else "l"
    if not (sequence.startswith("\x1b[") and sequence.endswith(final)):
        return False
    body = sequence[2:-1]
    if not body.startswith("?"):
        return False
    for part in body[1:].split(";"):
        if ":" in part:
            part = part.split(":", 1)[0]
        try:
            mode = int(part)
        except ValueError:
            continue
        if mode in ALT_SCREEN_MODES:
            return True
    return False


def is_terminal_query(sequence: str) -> bool:
    """True for escape sequences that ask the terminal to send a reply."""
    if sequence.startswith("\x1b]"):
        payload = sequence[2:]
        if payload.endswith("\x07"):
            payload = payload[:-1]
        elif payload.endswith("\x1b\\"):
            payload = payload[:-2]
        parts = payload.split(";")
        if not parts:
            return False
        code = parts[0]
        if code in {"4", "10", "11", "12", "17", "19", "22"}:
            return any(part == "?" or part.startswith("?") for part in parts[1:])
        return code == "52" and bool(parts) and parts[-1] == "?"

    if sequence.startswith("\x1bP"):
        payload = sequence[2:]
        if payload.endswith("\x1b\\"):
            payload = payload[:-2]
        elif payload.endswith("\x07"):
            payload = payload[:-1]
        return payload.startswith("+q") or payload.startswith("$q")

    if not (sequence.startswith("\x1b[") and len(sequence) >= 3):
        return False
    body = sequence[2:-1]
    final = sequence[-1]
    if final == "c":
        return all(char.isdigit() or char in ">=" for char in body)
    if final == "n":
        core = body[1:] if body.startswith("?") else body
        return bool(core) and core.isdigit()
    if final == "p":
        return "$" in body
    if final == "q":
        return body.startswith(">")
    if final == "u":
        return body.startswith("?")
    if final == "x":
        core = body[1:] if body.startswith(">") else body
        return core.isdigit()
    if final == "t":
        first = body.split(";", 1)[0]
        return first in {"11", "13", "14", "15", "16", "18", "19", "20", "21"}
    return False


def clean_line(text: str) -> str:
    """Clean one terminal line, keeping SGR colour/style codes.

    Progress-bar carriage returns keep the last draw, backspaces erase the
    character before them, tabs expand, and non-colour escapes are stripped.
    """
    text = text.rstrip("\r")
    tokens: list[tuple[bool, str]] = []
    index = 0
    length = len(text)
    while index < length:
        char = text[index]
        if char == "\x1b":
            result = read_escape(text, index)
            if result is None:
                break
            sequence, end = result
            if is_sgr(sequence):
                tokens.append((True, sequence))
            index = end
            continue
        if char == "\r":
            # Redraw from column zero: keep SGR state, drop visible cells.
            tokens = [(True, value) for is_sgr_token, value in tokens if is_sgr_token]
            index += 1
            continue
        if char == "\b":
            for position in range(len(tokens) - 1, -1, -1):
                if not tokens[position][0]:
                    tokens.pop(position)
                    break
            index += 1
            continue
        if char == "\t":
            visible = sum(1 for is_sgr_token, _ in tokens if not is_sgr_token)
            spaces = 8 - (visible % 8)
            tokens.extend((False, " ") for _ in range(spaces))
            index += 1
            continue
        code = ord(char)
        if code < 0x20 or code == 0x7F:
            index += 1
            continue
        tokens.append((False, char))
        index += 1
    return "".join(value for _, value in tokens)


def sgr_runs(
    text: str, initial: SgrState | None = None
) -> tuple[list[tuple[str, SgrState]], SgrState]:
    """Split text into ``(chunk, style)`` runs and return the final state."""
    state = initial if initial is not None else SgrState()
    runs: list[tuple[str, SgrState]] = []
    buffer: list[str] = []
    index = 0
    length = len(text)
    while index < length:
        if text[index] == "\x1b":
            result = read_escape(text, index)
            if result is None:
                break
            sequence, end = result
            if is_sgr(sequence):
                if buffer:
                    runs.append(("".join(buffer), state))
                    buffer = []
                state = apply_sgr(state, sequence[2:-1])
            index = end
            continue
        buffer.append(text[index])
        index += 1
    if buffer:
        runs.append(("".join(buffer), state))
    return runs, state
