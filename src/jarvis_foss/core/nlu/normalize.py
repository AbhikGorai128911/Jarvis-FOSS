"""Normalize raw user text into tokens for the smart parser."""

from __future__ import annotations

import re
from dataclasses import dataclass

from jarvis_foss.core.nlu.lexicon import (
    CONTRACTIONS,
    DROP_PHRASES,
    DROP_WORDS,
)

_PUNCTUATION = str.maketrans("", "", "?.!,:;")
_RAW_WORD_RE = re.compile(r"\S+")


@dataclass(frozen=True)
class AlignedText:
    """Normalized tokens plus their positions in the original input."""

    tokens: tuple[str, ...]
    token_raw: tuple[int, ...]
    raw_spans: tuple[tuple[int, int], ...]


def _expand_word(word: str) -> list[str]:
    lowered = word.lower().translate(_PUNCTUATION)
    if not lowered:
        return []
    expansion = CONTRACTIONS.get(lowered)
    if expansion is not None:
        return expansion.split()
    # Words such as "whatsapp" merely start with a contraction; only
    # whole-word contractions should be expanded.
    return [lowered]


def _drop_phrase_pairs(
    pairs: list[tuple[str, int]], phrase: tuple[str, ...]
) -> list[tuple[str, int]]:
    result: list[tuple[str, int]] = []
    index = 0
    length = len(phrase)
    while index < len(pairs):
        if (
            length
            and tuple(tok for tok, _ in pairs[index : index + length]) == phrase
        ):
            index += length
        else:
            result.append(pairs[index])
            index += 1
    return result


def analyze(text: str) -> AlignedText:
    """Normalize text while keeping a map back to original raw words."""
    raw_spans = tuple(
        (match.start(), match.end()) for match in _RAW_WORD_RE.finditer(text)
    )
    pairs: list[tuple[str, int]] = []
    for raw_index, (start, end) in enumerate(raw_spans):
        for token in _expand_word(text[start:end]):
            pairs.append((token, raw_index))

    for phrase in DROP_PHRASES:
        pairs = _drop_phrase_pairs(pairs, tuple(phrase.split()))

    filtered = [(tok, raw) for tok, raw in pairs if tok not in DROP_WORDS]
    return AlignedText(
        tokens=tuple(tok for tok, _ in filtered),
        token_raw=tuple(raw for _, raw in filtered),
        raw_spans=raw_spans,
    )


def normalize(text: str) -> list[str]:
    """Lowercase, strip punctuation, expand contractions, drop fillers."""
    return list(analyze(text).tokens)
