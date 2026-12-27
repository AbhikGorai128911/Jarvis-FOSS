"""Normalize raw user text into tokens for the smart parser."""

from __future__ import annotations

from jarvis_foss.core.nlu.lexicon import (
    CONTRACTIONS,
    DROP_PHRASES,
    DROP_WORDS,
)

_PUNCTUATION = str.maketrans("", "", "?.!,")


def _drop_phrase(tokens: list[str], phrase: tuple[str, ...]) -> list[str]:
    result: list[str] = []
    index = 0
    length = len(phrase)
    while index < len(tokens):
        if tuple(tokens[index : index + length]) == phrase:
            index += length
        else:
            result.append(tokens[index])
            index += 1
    return result


def normalize(text: str) -> list[str]:
    """Lowercase, strip punctuation, expand contractions, drop fillers."""
    lowered = text.lower().translate(_PUNCTUATION)
    for contraction, expansion in CONTRACTIONS.items():
        lowered = lowered.replace(contraction, expansion)

    tokens = lowered.split()

    for phrase in DROP_PHRASES:
        tokens = _drop_phrase(tokens, tuple(phrase.split()))

    return [token for token in tokens if token not in DROP_WORDS]
