"""Conversation state for follow-up answers and typo confirmations.

Pure standard library; no Termux or UI imports.
"""

from __future__ import annotations

from dataclasses import dataclass

from jarvis_foss.core.contacts import Contact
from jarvis_foss.core.envelope import Request
from jarvis_foss.core.nlu.lexicon import (
    ARTICLES,
    DEFAULT_STREAM,
    FOR_WORDS,
    GENERAL_ARTICLES,
    SCREEN_WORDS,
    SET_WORDS,
    STREAM_VALUES,
    TO_WORDS,
    TORCH,
    TURN,
)
from jarvis_foss.core.nlu.normalize import analyze


@dataclass
class FollowUp:
    """A missing-argument command waiting for the next line of input."""

    kind: str  # "volume" | "brightness" | "torch"
    stream: str = DEFAULT_STREAM
    text: str = ""


@dataclass
class FuzzyConfirmation:
    """A typo-corrected request waiting for a "yes" confirmation."""

    request: Request
    corrected_text: str
    original_text: str = ""


@dataclass
class ModelConfirmation:
    """A local-model suggested changing command waiting for yes/y."""

    request: Request
    label: str = ""


@dataclass
class ContactConfirmation:
    """A resolved contact action waiting for "yes"/"y" confirmation.

    ``action`` is ``"call"`` or ``"sms"`` (with the drafted message). Contact
    details and messages stay only in session state, never in a Request
    envelope.
    """

    action: str
    contact: Contact
    message: str = ""


@dataclass
class ContactChoices:
    """A list of matching contacts waiting for the user to pick one."""

    action: str
    contacts: tuple[Contact, ...]
    message: str = ""


@dataclass
class SmsDraft:
    """An SMS target waiting for the user to provide the message."""

    target: str


@dataclass
class MessengerPrompt:
    """A message request waiting for the messenger menu choice."""

    target: str
    message: str = ""


class ConversationSession:
    """Pending conversational state for one Jarvis-FOSS session."""

    def __init__(self) -> None:
        self.followup: FollowUp | None = None
        self.confirmation: FuzzyConfirmation | None = None
        self.model_confirmation: ModelConfirmation | None = None
        self.contact_confirmation: ContactConfirmation | None = None
        self.contact_choices: ContactChoices | None = None
        self.sms_draft: SmsDraft | None = None
        self.messenger_prompt: MessengerPrompt | None = None

    @property
    def has_pending(self) -> bool:
        return (
            self.followup is not None
            or self.confirmation is not None
            or self.model_confirmation is not None
            or self.contact_confirmation is not None
            or self.contact_choices is not None
            or self.sms_draft is not None
            or self.messenger_prompt is not None
        )

    def clear(self) -> None:
        self.followup = None
        self.confirmation = None
        self.model_confirmation = None
        self.contact_confirmation = None
        self.contact_choices = None
        self.sms_draft = None
        self.messenger_prompt = None

    reset = clear

    def set_followup(
        self, follow_up: FollowUp
    ) -> FollowUp:
        self.clear()
        self.followup = follow_up
        return follow_up

    def set_confirmation(
        self, confirmation: FuzzyConfirmation
    ) -> FuzzyConfirmation:
        self.clear()
        self.confirmation = confirmation
        return confirmation

    def set_model_confirmation(
        self, confirmation: ModelConfirmation
    ) -> ModelConfirmation:
        self.clear()
        self.model_confirmation = confirmation
        return confirmation

    def set_contact_confirmation(
        self, confirmation: ContactConfirmation
    ) -> ContactConfirmation:
        self.clear()
        self.contact_confirmation = confirmation
        return confirmation

    def set_contact_choices(
        self, choices: ContactChoices
    ) -> ContactChoices:
        self.clear()
        self.contact_choices = choices
        return choices

    def set_sms_draft(self, draft: SmsDraft) -> SmsDraft:
        self.clear()
        self.sms_draft = draft
        return draft

    def set_messenger_prompt(self, prompt: MessengerPrompt) -> MessengerPrompt:
        self.clear()
        self.messenger_prompt = prompt
        return prompt


#: Intents allowed to run immediately after a typo correction.
DIRECT_FUZZY_INTENTS = frozenset(
    {
        "torch.set",
        "battery.get",
        "volume.get",
        "volume.set",
        "brightness.set",
        "vibrate",
        "wifi.get",
        "media.pause",
        "media.resume",
        "media.stop",
    }
)


def is_direct_fuzzy(request: Request) -> bool:
    """Return True when a fuzzy-matched intent may run without asking."""
    return request.intent in DIRECT_FUZZY_INTENTS


def is_cancel(text: str) -> bool:
    """Return True for the phrases that drop a pending question."""
    tokens = tuple(analyze(text).tokens)
    return tokens in (
        ("cancel",),
        ("never", "mind"),
        ("nevermind",),
        ("no",),
    )


def is_yes(text: str) -> bool:
    """Return True only for an affirmative "yes" answer."""
    tokens = tuple(analyze(text).tokens)
    return tokens == ("yes",)


def is_yes_or_y(text: str) -> bool:
    """Return True only for an explicit "yes" or "y" answer.

    Unlike typo confirmations, call confirmations must not ignore filler
    words: "yes please" is not an explicit "yes" and must cancel.
    """
    return str(text).strip().casefold() in ("yes", "y")


def _consume_optional(tokens: list[str], index: int, words: tuple[str, ...]) -> int:
    if index < len(tokens) and tokens[index] in words:
        return index + 1
    return index


def classify_followup(text: str) -> FollowUp | None:
    """Return the follow-up question kind for a missing-argument command."""
    tokens = analyze(text).tokens
    if not tokens:
        return None

    # --- volume ---
    if "volume" in tokens:
        index = 0
        has_action = False
        if index < len(tokens) and tokens[index] in SET_WORDS:
            index += 1
            has_action = True
        index = _consume_optional(tokens, index, GENERAL_ARTICLES)
        stream = DEFAULT_STREAM
        if index < len(tokens) and tokens[index] in STREAM_VALUES:
            stream = STREAM_VALUES[tokens[index]]
            index += 1
        if (
            has_action
            and index < len(tokens)
            and tokens[index] == "volume"
        ):
            rest = tokens[index + 1 :]
            if all(word in TO_WORDS or word in FOR_WORDS for word in rest):
                return FollowUp("volume", stream=stream, text=text)

    # --- brightness ---
    if "brightness" in tokens:
        index = 0
        has_action = False
        if index < len(tokens) and tokens[index] in SET_WORDS:
            index += 1
            has_action = True
        index = _consume_optional(tokens, index, GENERAL_ARTICLES)
        index = _consume_optional(tokens, index, SCREEN_WORDS)
        if (
            has_action
            and index < len(tokens)
            and tokens[index] == "brightness"
        ):
            rest = tokens[index + 1 :]
            if all(word in TO_WORDS or word in FOR_WORDS for word in rest):
                return FollowUp("brightness", text=text)

    # --- torch ---
    if tokens and tokens[0] in TURN:
        index = 1
        index = _consume_optional(tokens, index, GENERAL_ARTICLES)
        torch_phrases = tuple(
            tuple(phrase.split()) for phrase in TORCH
        )
        matched = False
        for phrase in torch_phrases:
            if tuple(tokens[index : index + len(phrase)]) == phrase:
                index += len(phrase)
                matched = True
                break
        if matched:
            rest = tokens[index:]
            if all(word in TO_WORDS or word in FOR_WORDS for word in rest):
                return FollowUp("torch", text=text)

    return None


def resolve_followup(followup: FollowUp, text: str) -> Request | None:
    """Resolve the user's answer into a Request, or None if not valid."""
    from jarvis_foss.core.parser import ParseError, parse_command

    answer = text.strip()
    if not answer:
        return None

    try:
        if followup.kind == "volume":
            request = None
            for probe in (
                f"set {followup.stream} volume to {answer}",
                f"volume {answer}",
            ):
                try:
                    candidate = parse_command(probe)
                except ParseError:
                    continue
                if candidate.intent == "volume.set":
                    request = candidate
                    break
            if request is None:
                return None
        elif followup.kind == "brightness":
            try:
                request = parse_command(f"set brightness to {answer}")
            except ParseError:
                return None
            if request.intent != "brightness.set":
                return None
        elif followup.kind == "torch":
            tokens = analyze(answer).tokens
            on = "on" in tokens
            off = "off" in tokens
            if on == off:
                return None
            request = parse_command(f"torch {'on' if on else 'off'}")
            if request.intent != "torch.set":
                return None
        else:
            return None
    except ParseError:
        return None

    request.source = {
        "text": answer,
        "rule": request.source["rule"],
        "match": request.source.get("match", "smart"),
    }
    return request


Session = ConversationSession

__all__ = [
    "ContactChoices",
    "ContactConfirmation",
    "ConversationSession",
    "DIRECT_FUZZY_INTENTS",
    "FollowUp",
    "FuzzyConfirmation",
    "MessengerPrompt",
    "ModelConfirmation",
    "SmsDraft",
    "Session",
    "classify_followup",
    "is_cancel",
    "is_direct_fuzzy",
    "is_yes",
    "is_yes_or_y",
    "resolve_followup",
]
