"""Reusable contact lookup, phone-number cleaning and confirmation helpers.

Pure standard library; no Termux or UI imports. Shared by calling now and
messaging later. Contact names and numbers are never logged here.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

#: Characters that must never be accepted in a phone number.
FORBIDDEN_NUMBER_CHARS = ("*", "#", ",")

_ASCII_DIGITS = "0123456789"
_PHONE_FORMAT_CHARS = frozenset(_ASCII_DIGITS + "+-.() ")


class PhoneNumberError(ValueError):
    """Raised when a phone number cannot be safely cleaned."""


@dataclass(frozen=True)
class Contact:
    """A single contact entry with a name and phone number."""

    name: str
    number: str

    @property
    def display_name(self) -> str:
        """Name shown to the user, falling back to the number."""
        name = self.name.strip()
        return name if name else self.number.strip()


@dataclass(frozen=True)
class ContactMatch:
    """Result of looking up a contact name."""

    status: str  # "match" | "multiple" | "none"
    contacts: tuple[Contact, ...] = ()


def normalize_phone_number(raw: str) -> str:
    """Clean a phone number to digits with a single leading ``+``.

    Rejects ``*``, ``#`` and commas. Raises :class:`PhoneNumberError` when
    the input contains no digits.
    """
    value = str(raw).strip()
    if any(char in value for char in FORBIDDEN_NUMBER_CHARS):
        raise PhoneNumberError("Phone number must not contain *, # or comma.")
    digits = "".join(char for char in value if char in _ASCII_DIGITS)
    if not digits:
        raise PhoneNumberError("Phone number has no digits.")
    return "+" + digits


def looks_like_phone_number(raw: str) -> bool:
    """Return True when ``raw`` looks like a dialable number, not a name."""
    value = str(raw).strip()
    if not value:
        return False
    if any(char in value for char in FORBIDDEN_NUMBER_CHARS):
        return False
    if not any(char in _ASCII_DIGITS for char in value):
        return False
    return all(char in _PHONE_FORMAT_CHARS for char in value)


def contacts_from_entries(entries: Any) -> list[Contact]:
    """Convert platform contact dicts (or Contact objects) to a list."""
    if isinstance(entries, dict):
        entries = entries.get("contacts", [])
    if not isinstance(entries, (list, tuple)):
        return []
    contacts: list[Contact] = []
    for entry in entries:
        if isinstance(entry, Contact):
            contacts.append(entry)
            continue
        if not isinstance(entry, dict):
            continue
        name = entry.get("name")
        number = entry.get("number")
        if name is None and number is None:
            continue
        contacts.append(
            Contact(
                name="" if name is None else str(name),
                number="" if number is None else str(number),
            )
        )
    return contacts


def match_contacts(
    contacts: Iterable[Contact] | Iterable[dict[str, Any]],
    query: str,
) -> ContactMatch:
    """Look up a name ignoring case; exact name wins over partial matches."""
    entries = contacts_from_entries(list(contacts))
    needle = " ".join(str(query).split()).casefold()
    if not needle:
        return ContactMatch("none")

    exact: list[Contact] = []
    seen_exact: set[tuple[str, str]] = set()
    for contact in entries:
        name_key = " ".join(contact.name.split()).casefold()
        if name_key != needle:
            continue
        key = (contact.name, contact.number)
        if key in seen_exact:
            continue
        seen_exact.add(key)
        exact.append(contact)
    if exact:
        if len(exact) == 1:
            return ContactMatch("match", (exact[0],))
        return ContactMatch("multiple", tuple(exact))

    partial: list[Contact] = []
    seen_partial: set[tuple[str, str]] = set()
    for contact in entries:
        name_key = " ".join(contact.name.split()).casefold()
        if needle not in name_key:
            continue
        key = (contact.name, contact.number)
        if key in seen_partial:
            continue
        seen_partial.add(key)
        partial.append(contact)
    if len(partial) == 1:
        return ContactMatch("match", (partial[0],))
    if len(partial) > 1:
        return ContactMatch("multiple", tuple(partial))
    return ContactMatch("none")


def format_contact_confirmation(action_label: str, contact: Contact) -> str:
    """Return e.g. ``Call Mom (555-0100)?`` or ``Call +15550100?``."""
    label = action_label.strip()
    name = contact.name.strip()
    number = contact.number.strip()
    if name:
        return f"{label} {name} ({number})?"
    return f"{label} {number}?"


def format_sms_confirmation(contact: Contact, message: str) -> str:
    """Return e.g. ``Send SMS to Mom (555-0100) saying "Hi"?``."""
    name = contact.name.strip()
    number = contact.number.strip()
    if name:
        target = f"{name} ({number})"
    else:
        target = number
    return f'Send SMS to {target} saying "{message}"?'


def pick_contact(contacts: Iterable[Contact], answer: str) -> Contact | None:
    """Resolve a reply to a numbered contact-choice list.

    Accepts a 1-based list number, an exact name (case-insensitive) or an
    exact phone number (cleaned). Returns None when nothing matches.
    """
    entries = list(contacts)
    text = str(answer).strip()
    if not text or not entries:
        return None

    if text.isdigit():
        index = int(text)
        if 1 <= index <= len(entries):
            return entries[index - 1]
        return None

    lowered = " ".join(text.split()).casefold()
    name_matches = [
        contact
        for contact in entries
        if " ".join(contact.name.split()).casefold() == lowered
    ]
    if len(name_matches) == 1:
        return name_matches[0]

    try:
        wanted_number = normalize_phone_number(text)
    except PhoneNumberError:
        wanted_number = None
    if wanted_number is not None:
        number_matches: list[Contact] = []
        for contact in entries:
            try:
                if normalize_phone_number(contact.number) == wanted_number:
                    number_matches.append(contact)
            except PhoneNumberError:
                continue
        if len(number_matches) == 1:
            return number_matches[0]
    return None


__all__ = [
    "Contact",
    "ContactMatch",
    "FORBIDDEN_NUMBER_CHARS",
    "PhoneNumberError",
    "contacts_from_entries",
    "format_contact_confirmation",
    "format_sms_confirmation",
    "looks_like_phone_number",
    "match_contacts",
    "normalize_phone_number",
    "pick_contact",
]
