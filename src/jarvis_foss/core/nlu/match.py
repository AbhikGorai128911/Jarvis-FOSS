"""Token matcher for the offline smart parser.

Every pattern must consume ALL tokens to match.
"""

from __future__ import annotations

from typing import Any, Iterator

from jarvis_foss.core.nlu.lexicon import (
    AMBIGUOUS_ONLY,
    DOMAIN_WORDS,
    NEGATIONS,
    NUMBER_WORDS,
    PATTERNS,
    PAYLOAD_PATTERNS,
    PERCENT_SUFFIX,
    PERCENT_WORDS,
    QUERY_DOMAIN_WORDS,
    QUERY_WORDS,
    TORCH,
    VALUE_WORDS,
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


def _parse_int_token(token: str) -> int | None:
    body = token
    if body[:1] in ("+", "-"):
        body = body[1:]
    if not body or not body.isdigit():
        return None
    return int(token)


def _parse_number_words(
    tokens: list[str], position: int
) -> tuple[int, int] | None:
    index = position
    total = 0
    current = 0
    consumed = 0
    while index < len(tokens):
        word = tokens[index]
        if word not in NUMBER_WORDS:
            break
        value = NUMBER_WORDS[word]
        if value >= 100:
            total += (current or 1) * value
            current = 0
        else:
            current += value
        consumed += 1
        index += 1
    if consumed == 0:
        return None
    return total + current, consumed


def _match_values(
    tokens: list[str], position: int, forms: tuple[str, ...]
) -> Iterator[tuple[int, dict[str, Any]]]:
    token = tokens[position]

    if token.endswith(PERCENT_SUFFIX) and len(token) > 1:
        prefix = token[:-1]
        value = _parse_int_token(prefix)
        if value is None and prefix in NUMBER_WORDS:
            value = NUMBER_WORDS[prefix]
        if value is not None and "percent" in forms:
            yield position + 1, {"type": "percent", "value": value}

    value = _parse_int_token(token)
    if value is not None:
        if "number" in forms:
            yield position + 1, {"type": "number", "value": value}
        if (
            "percent" in forms
            and position + 1 < len(tokens)
            and tokens[position + 1] in PERCENT_WORDS
        ):
            yield position + 2, {"type": "percent", "value": value}

    parsed = _parse_number_words(tokens, position)
    if parsed is not None:
        value, consumed = parsed
        if "number" in forms:
            yield position + consumed, {"type": "number", "value": value}
        if (
            "percent" in forms
            and position + consumed < len(tokens)
            and tokens[position + consumed] in PERCENT_WORDS
        ):
            yield position + consumed + 1, {
                "type": "percent",
                "value": value,
            }

    if token in VALUE_WORDS:
        kind = VALUE_WORDS[token]
        if kind in forms:
            yield position + 1, {"type": kind}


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
        if position < len(tokens) and tokens[position] in element["values"]:
            token = tokens[position]
            yield position + 1, {
                element["name"]: element["values"][token]
            }
        if element.get("optional"):
            yield position, {}

    elif kind == "value":
        if position < len(tokens):
            forms = element.get("forms", ("number",))
            for next_position, descriptor in _match_values(
                tokens, position, forms
            ):
                yield next_position, {element["name"]: descriptor}


def match_pattern(
    tokens: list[str],
    elements: tuple[dict[str, Any], ...] | list[dict[str, Any]],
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


def _match_sequence_ends(
    tokens: list[str],
    start: int,
    elements: tuple[dict[str, Any], ...] | list[dict[str, Any]],
) -> list[int]:
    def walk(position: int, index: int) -> set[int]:
        if index == len(elements):
            return {position}
        results: set[int] = set()
        for next_position, _binding in _match_element(
            tokens, position, elements[index]
        ):
            results.update(walk(next_position, index + 1))
        return results

    return sorted(walk(start, 0))


def _leading_negation(tokens: list[str]) -> tuple[int, bool]:
    index = 0
    negated = False
    while True:
        matched = False
        for phrase in NEGATIONS:
            parts = _phrase_tokens(phrase)
            if parts and _contains_phrase(tokens, parts, index):
                index += len(parts)
                negated = True
                matched = True
                break
        if not matched:
            return index, negated


_QUOTE_PAIRS = {
    '"': '"',
    "'": "'",
    "“": "”",
    "‘": "’",
    "«": "»",
    "「": "」",
}


def _strip_outer_quotes(value: str) -> str:
    if len(value) >= 2:
        closing = _QUOTE_PAIRS.get(value[0])
        if closing is not None and value[-1] == closing:
            return value[1:-1]
    return value


def parse_smart_payload(aligned: Any, text: str) -> dict[str, Any] | None:
    """Match free-text/path grammar tokens and extract the payload from text."""
    tokens = list(aligned.tokens)
    if not tokens:
        return None

    neg_end, has_negation = _leading_negation(tokens)
    starts: list[tuple[int, bool]] = [(0, False)]
    if has_negation and neg_end > 0:
        starts.append((neg_end, True))

    best: dict[str, Any] | None = None
    best_rank: tuple[int, int, int] | None = None

    for pattern in PAYLOAD_PATTERNS:
        prefix = pattern["prefix"]
        suffix = pattern.get("suffix", ())
        for prefix_start, negated in starts:
            for prefix_end in _match_sequence_ends(
                tokens, prefix_start, prefix
            ):
                if prefix_end <= 0:
                    continue
                if prefix_end < prefix_start:
                    continue

                if suffix:
                    suffix_starts = []
                    for suffix_start in range(prefix_end, len(tokens) + 1):
                        if len(tokens) in _match_sequence_ends(
                            tokens, suffix_start, suffix
                        ):
                            suffix_starts.append(suffix_start)
                    if not suffix_starts:
                        continue
                else:
                    suffix_starts = [len(tokens)]

                for suffix_start in suffix_starts:
                    if suffix_start < prefix_end:
                        continue
                    node = {
                        "intent": pattern["intent"],
                        "arg": pattern["arg"],
                        "rule": pattern["rule"],
                        "negated": negated,
                        "prefix_end": prefix_end,
                        "suffix_start": suffix_start,
                    }
                    raw_start = aligned.token_raw[prefix_end - 1] + 1
                    if suffix:
                        if suffix_start >= len(tokens):
                            raw_end = len(aligned.raw_spans)
                        else:
                            raw_end = aligned.token_raw[suffix_start]
                    else:
                        raw_end = len(aligned.raw_spans)
                    node["raw_start"] = raw_start
                    node["raw_end"] = raw_end

                    rank = (
                        prefix_end + (len(tokens) - suffix_start),
                        prefix_end,
                        len(tokens) - suffix_start,
                    )
                    if best_rank is None or rank > best_rank:
                        best = node
                        best_rank = rank

    if best is None:
        return None
    if best["negated"]:
        return {"intent": "noop"}

    raw_start = best["raw_start"]
    raw_end = best["raw_end"]
    raw_spans = aligned.raw_spans
    if raw_start >= raw_end or raw_start >= len(raw_spans) or raw_end <= 0:
        return None
    payload = text[
        raw_spans[raw_start][0] : raw_spans[raw_end - 1][1]
    ]
    payload = _strip_outer_quotes(payload)
    if not payload.strip():
        return None
    return {
        "intent": best["intent"],
        "args": {best["arg"]: payload},
        "rule": best["rule"],
        "payload": payload,
    }


def _has_torch_word(tokens: list[str]) -> bool:
    return _contains_any_phrase(tokens, TORCH)


def _has_domain_word(tokens: list[str]) -> bool:
    if _has_torch_word(tokens):
        return True
    return any(token in DOMAIN_WORDS for token in tokens)


def _is_negated(tokens: list[str]) -> bool:
    return _contains_any_phrase(tokens, NEGATIONS)


def _query_intent(tokens: list[str]) -> str | None:
    if not tokens or tokens[0] not in QUERY_WORDS:
        return None
    if _has_torch_word(tokens):
        return "query_torch"
    if "volume" in tokens or "mute" in tokens:
        return "query_volume"
    if "battery" in tokens:
        return "query_battery"
    if "brightness" in tokens or "screen" in tokens:
        return "query_brightness"
    if "vibrate" in tokens:
        return "query_vibrate"
    for intent, words in QUERY_DOMAIN_WORDS.items():
        if any(token in words for token in tokens):
            return intent
    return None


def parse_smart(tokens: list[str]) -> dict[str, Any] | None:
    """Parse normalized tokens into a smart intent, or None for no match."""
    if _is_negated(tokens) and _has_domain_word(tokens):
        return {"intent": "noop"}

    if tuple(tokens) in AMBIGUOUS_ONLY:
        return {"intent": "noop"}

    query = _query_intent(tokens)
    if query is not None:
        return {"intent": query}

    for pattern in PATTERNS:
        bindings = match_pattern(tokens, pattern["elements"])
        if bindings is not None:
            args = dict(pattern.get("fixed") or {})
            args.update(bindings)
            return {
                "intent": pattern["intent"],
                "args": args,
                "rule": pattern["rule"],
            }
    return None
