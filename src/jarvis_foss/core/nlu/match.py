"""Token matcher for the offline smart parser.

Every pattern must consume ALL tokens to match.
"""

from __future__ import annotations

from typing import Any, Iterator

from jarvis_foss.core.nlu.lexicon import (
    NEGATIONS,
    PATTERNS,
    QUERY_WORDS,
    TORCH,
)


def _phrase_tokens(phrase: str) -> tuple[str, ...]:
    return tuple(phrase.split())


def _contains_phrase(
    tokens: list[str], phrase: tuple[str, ...], start: int = 0
) -> bool:
    end = start + len(phrase)
    return end <= len(tokens) and tuple(tokens[start:end]) == phrase


def _contains_any_phrase(tokens: list[str], phrases: tuple[str, ...]) -> bool:
    for phrase in phrases:
        parts = _phrase_tokens(phrase)
        for index in range(len(tokens) - len(parts) + 1):
            if _contains_phrase(tokens, parts, index):
                return True
    return False


def _match_element(
    tokens: list[str], position: int, element: dict[str, Any]
) -> Iterator[tuple[int, dict[str, Any]]]:
    kind = element["kind"]

    if kind == "literal":
        if position < len(tokens) and tokens[position] == element["word"]:
            yield position + 1, {}

    elif kind == "optional":
        if position < len(tokens) and tokens[position] in element["words"]:
            yield position + 1, {}
        # Optional elements may always be skipped.
        yield position, {}

    elif kind == "synonym":
        for phrase in element["phrases"]:
            parts = _phrase_tokens(phrase)
            if _contains_phrase(tokens, parts, position):
                yield position + len(parts), {}

    elif kind == "slot":
        if position < len(tokens):
            token = tokens[position]
            if token in element["values"]:
                yield position + 1, {element["name"]: element["values"][token]}


def match_pattern(
    tokens: list[str], elements: tuple[dict[str, Any], ...] | list[dict[str, Any]]
) -> dict[str, Any] | None:
    """Return slot bindings if the pattern consumes every token, else None."""

    def walk(
        position: int,
        remaining: int,
        bindings: dict[str, Any],
    ) -> dict[str, Any] | None:
        if remaining == len(elements):
            return bindings if position == len(tokens) else None

        for next_position, binding in _match_element(
            tokens, position, elements[remaining]
        ):
            merged = dict(bindings)
            merged.update(binding)
            matched = walk(next_position, remaining + 1, merged)
            if matched is not None:
                return matched
        return None

    return walk(0, 0, {})


def _has_torch_word(tokens: list[str]) -> bool:
    return _contains_any_phrase(tokens, TORCH)


def _is_negated(tokens: list[str]) -> bool:
    return _contains_any_phrase(tokens, NEGATIONS)


def _is_query(tokens: list[str]) -> bool:
    return any(token in QUERY_WORDS for token in tokens)


def parse_smart(tokens: list[str]) -> dict[str, Any] | None:
    """Parse normalized tokens into a smart intent, or None for no match."""
    if _is_negated(tokens) and _has_torch_word(tokens):
        return {"intent": "noop"}

    if _is_query(tokens) and _has_torch_word(tokens):
        return {"intent": "query_torch"}

    for pattern in PATTERNS:
        bindings = match_pattern(tokens, pattern["elements"])
        if bindings is not None:
            return {
                "intent": pattern["intent"],
                "args": bindings,
                "rule": pattern["rule"],
            }
    return None
