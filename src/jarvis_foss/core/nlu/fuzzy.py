"""Offline typo correction for smart parser command words.

Only single-edit (including adjacent transposition) corrections are made for
tokens of five or more letters (plus the short command words wake, wifi, scan
and pick). Payload text, paths, numbers and negations are never corrected. If
a token has more than one possible correction, nothing is corrected.
"""

from __future__ import annotations

from dataclasses import dataclass

from jarvis_foss.core.nlu import lexicon
from jarvis_foss.core.nlu.normalize import AlignedText, analyze


_COMMAND_WORDS = (
    "battery",
    "torch",
    "clip",
    "volume",
    "brightness",
    "vibrate",
    "toast",
    "notify",
    "notification",
    "say",
    "speak",
    "wifi",
    "location",
    "photo",
    "picture",
    "camera",
    "selfie",
    "record",
    "recording",
    "play",
    "media",
    "listen",
    "share",
    "open",
    "dialog",
    "clipboard",
    "front",
    "back",
    "start",
    "stop",
    "pause",
    "resume",
    "alarm",
    "music",
    "ring",
    "system",
    "call",
    "half",
    "max",
    "full",
    "mute",
    "screen",
    "wake",
    "wakelock",
    "wifi",
    "fingerprint",
    "fingerprints",
    "biometric",
    "biometrics",
    "scan",
    "rescan",
    "index",
    "pick",
    "choose",
    "select",
    "import",
    "register",
    "refresh",
    "contact",
    "contacts",
    "number",
    "numbers",
)

_COMMON_WORDS = (
    "please",
    "jarvis",
    "can",
    "could",
    "would",
    "will",
    "you",
    "i",
    "me",
    "my",
    "your",
    "our",
    "the",
    "a",
    "an",
    "this",
    "that",
    "these",
    "those",
    "it",
    "to",
    "for",
    "of",
    "on",
    "off",
    "in",
    "inside",
    "at",
    "from",
    "with",
    "using",
    "and",
    "or",
    "not",
    "do",
    "does",
    "did",
    "is",
    "are",
    "am",
    "was",
    "were",
    "have",
    "has",
    "what",
    "which",
    "where",
    "when",
    "why",
    "how",
    "who",
    "much",
    "left",
    "right",
    "now",
    "current",
    "connection",
    "status",
    "info",
    "information",
    "details",
    "name",
    "level",
    "saying",
    "reads",
    "reading",
    "aloud",
    "loud",
    "out",
    "text",
    "question",
    "message",
    "input",
    "voice",
    "recognition",
    "listening",
    "turned",
    "turn",
    "switch",
    "like",
    "must",
    "would",
    "never",
    "mind",
    "cancel",
    "yes",
    "no",
    "okay",
    "ok",
    "it",
    "s",
)


def _add_words(target: set[str], values: object) -> None:
    if isinstance(values, str):
        for part in values.split():
            word = part.lower().strip("?.!,:;")
            if word:
                target.add(word)
        return
    if isinstance(values, dict):
        for key, value in values.items():
            _add_words(target, key)
            _add_words(target, value)
        return
    if isinstance(values, (list, tuple, set, frozenset)):
        for value in values:
            _add_words(target, value)


def _build_vocab() -> tuple[frozenset[str], frozenset[str]]:
    targets: set[str] = set()
    _add_words(targets, _COMMAND_WORDS)
    for pattern in lexicon.PATTERNS + lexicon.PAYLOAD_PATTERNS:
        for key in ("elements", "prefix", "suffix"):
            elements = pattern.get(key, ())
            if isinstance(elements, dict):
                elements = (elements,)
            for element in elements:
                kind = element.get("kind")
                if kind == "literal":
                    _add_words(targets, element.get("word", ""))
                elif kind == "optional":
                    _add_words(targets, element.get("words", ()))
                elif kind == "synonym":
                    _add_words(targets, element.get("phrases", ()))
                elif kind == "slot":
                    _add_words(targets, element.get("values", {}))
    for name in dir(lexicon):
        if name.startswith("_"):
            continue
        value = getattr(lexicon, name)
        if name in (
            "CONTRACTIONS",
            "DROP_WORDS",
            "DROP_PHRASES",
            "NEGATIONS",
            "QUERY_WORDS",
            "NUMBER_WORDS",
            "STREAM_VALUES",
            "VALUE_WORDS",
            "CAMERA_VALUES",
            "PERCENT_WORDS",
            "AMBIGUOUS_ONLY",
            "QUERY_DOMAIN_WORDS",
            "PATTERNS",
            "PAYLOAD_PATTERNS",
        ):
            continue
        if isinstance(value, (str, tuple, list, set, frozenset, dict)):
            _add_words(targets, value)
    for word in (
        lexicon.ON,
        lexicon.OFF,
        lexicon.NUMBER_WORDS.keys(),
        lexicon.STREAM_VALUES.keys(),
        lexicon.VALUE_WORDS.keys(),
        lexicon.CAMERA_VALUES.keys(),
        lexicon.PERCENT_WORDS,
        lexicon.NEGATIONS,
        lexicon.QUERY_WORDS,
        lexicon.DROP_WORDS,
        lexicon.DROP_PHRASES,
    ):
        _add_words(targets, word)

    known = set(targets)
    _add_words(known, _COMMON_WORDS)
    _add_words(known, lexicon.NUMBER_WORDS)
    _add_words(known, lexicon.NEGATIONS)
    _add_words(known, lexicon.QUERY_WORDS)
    return frozenset(targets), frozenset(known)


FUZZY_TARGETS, KNOWN_WORDS = _build_vocab()

#: Canonical words that introduce a free-text or path payload.
_PAYLOAD_MARKERS = frozenset(
    {
        "say",
        "speak",
        "toast",
        "notify",
        "notification",
        "ask",
        "prompt",
        "dialog",
        "share",
        "send",
        "open",
        "launch",
        "play",
        "playing",
        "copy",
        "clip",
        "scan",
        "rescan",
        "index",
        "add",
        "include",
        "register",
        "update",
        "refresh",
        "rebuild",
        "reindex",
        "pick",
        "choose",
        "select",
        "grab",
        "import",
        "browse",
    }
)


@dataclass(frozen=True)
class FuzzyCorrection:
    """Result of correcting one or more typo tokens."""

    corrected_text: str
    corrected_tokens: tuple[str, ...]
    changes: tuple[tuple[str, str], ...]


def _within_one_edit(a: str, b: str) -> bool:
    """Return True if a and b are one insertion/deletion/substitution or
    adjacent transposition apart."""
    if a == b:
        return False
    la, lb = len(a), len(b)
    if abs(la - lb) > 1:
        return False
    if la == lb:
        diff = [i for i in range(la) if a[i] != b[i]]
        if len(diff) == 1:
            return True
        if (
            len(diff) == 2
            and diff[1] == diff[0] + 1
            and a[diff[0]] == b[diff[1]]
            and a[diff[1]] == b[diff[0]]
        ):
            return True
        return False
    # Ensure a is the shorter string.
    if la > lb:
        a, b = b, a
        la, lb = lb, la
    i = j = 0
    skipped = False
    while i < la and j < lb:
        if a[i] == b[j]:
            i += 1
            j += 1
            continue
        if skipped:
            return False
        skipped = True
        j += 1
    return True


def _is_number_token(token: str) -> bool:
    if token in lexicon.NUMBER_WORDS:
        return True
    body = token
    if body[:1] in ("+", "-"):
        body = body[1:]
    if body.endswith(lexicon.PERCENT_SUFFIX):
        body = body[:-1]
    return bool(body) and body.isdigit()


#: Short four-letter command words that still deserve typo correction.
_SHORT_COMMAND_TARGETS = frozenset({"wake", "wifi", "scan", "pick"})


def _candidates(token: str) -> list[str]:
    if len(token) < 4:
        return []
    return sorted(
        word
        for word in FUZZY_TARGETS
        if (
            len(word) >= 5 or word in _SHORT_COMMAND_TARGETS
        ) and _within_one_edit(token, word)
    )


def _protected_indices(
    tokens: list[str], tentative: dict[int, str]
) -> set[int]:
    """Return token positions that belong to payload/path text."""
    protected: set[int] = set()
    n = len(tokens)
    for index, token in enumerate(tokens):
        canonical = tentative.get(index, token)
        marker = canonical if canonical in _PAYLOAD_MARKERS else token
        if marker not in _PAYLOAD_MARKERS:
            continue
        if marker == "clip":
            if index + 1 < n and tokens[index + 1] == "set":
                protected.update(range(index + 2, n))
            continue
        if marker == "copy":
            end = n
            if index + 1 < n:
                last = tokens[-1]
                last_candidates = _candidates(last)
                if (
                    last == "clipboard"
                    or "clipboard" in last_candidates
                    or last in ("to",)
                ):
                    end = n - 1
                    # Also keep the trailing "to <article> clipboard" grammar
                    # words unprotected where they are known keywords.
                    while end > index + 1 and tokens[end - 1] in (
                        "to",
                        "the",
                        "my",
                        "your",
                        "a",
                        "an",
                    ):
                        end -= 1
            protected.update(range(index + 1, max(index + 1, end)))
            continue
        protected.update(range(index + 1, n))
    return protected


def correct_typos(
    text: str, aligned: AlignedText | None = None
) -> FuzzyCorrection | None:
    """Return typo corrections for ``text``, or None when nothing is safe.

    None is returned when there are no typos or when any token is ambiguous.
    """
    aligned = aligned or analyze(text)
    tokens = list(aligned.tokens)
    if not tokens:
        return None

    tentative: dict[int, str] = {}
    for index, token in enumerate(tokens):
        if len(token) < 4:
            continue
        if _is_number_token(token):
            continue
        if token in lexicon.NEGATIONS or token in ("never", "not"):
            continue
        if token in KNOWN_WORDS:
            continue
        matches = _candidates(token)
        if len(matches) > 1:
            return None
        if len(matches) == 1:
            tentative[index] = matches[0]

    if not tentative:
        return None

    protected = _protected_indices(tokens, tentative)
    for index in list(tentative):
        if index in protected:
            del tentative[index]
    if not tentative:
        return None

    corrected_tokens = tuple(
        tentative.get(index, token) for index, token in enumerate(tokens)
    )
    changes = tuple(
        (tokens[index], canonical)
        for index, canonical in sorted(tentative.items())
    )

    # Rebuild the original text with raw-span replacements so paths and
    # capitalisation outside the corrected word stay untouched.
    replacements: dict[int, str] = {}
    for index, canonical in tentative.items():
        raw_index = aligned.token_raw[index]
        token = tokens[index]
        start, end = aligned.raw_spans[raw_index]
        word = text[start:end]
        position = word.lower().find(token)
        if position >= 0:
            replacements[raw_index] = (
                word[:position]
                + canonical
                + word[position + len(token) :]
            )
        else:
            replacements[raw_index] = canonical

    parts: list[str] = []
    cursor = 0
    for raw_index, (start, end) in enumerate(aligned.raw_spans):
        parts.append(text[cursor:start])
        parts.append(replacements.get(raw_index, text[start:end]))
        cursor = end
    parts.append(text[cursor:])
    corrected_text = "".join(parts)
    return FuzzyCorrection(
        corrected_text=corrected_text,
        corrected_tokens=corrected_tokens,
        changes=changes,
    )


__all__ = [
    "FuzzyCorrection",
    "FUZZY_TARGETS",
    "KNOWN_WORDS",
    "correct_typos",
]
