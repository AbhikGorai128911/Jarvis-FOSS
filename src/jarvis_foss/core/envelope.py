"""JSON request/response envelopes for Jarvis-FOSS.

Pure standard library; no Termux or UI imports.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, is_dataclass, asdict
from typing import Any

from jarvis_foss.core.registry import RegistryError, validate_arguments

ERROR_CODES = (
    "missing_argument",
    "invalid_argument",
    "unknown_request",
    "permission_missing",
    "tool_missing",
    "timeout",
    "not_found",
    "failed",
)
_VALID_ERROR_CODES = frozenset(ERROR_CODES)
_ID_RE = re.compile(r"^r-\d{4,}$")


class EnvelopeValidationError(ValueError):
    """Raised when an envelope fails validation."""

    def __init__(self, message: str, code: str = "invalid_argument") -> None:
        super().__init__(message)
        self.code = code if code in _VALID_ERROR_CODES else "failed"


_request_counter = 0


def next_request_id() -> str:
    """Return the next sequential request id: r-0001, r-0002, ..."""
    global _request_counter
    _request_counter += 1
    return f"r-{_request_counter:04d}"


def reset_request_counter(value: int = 0) -> None:
    """Reset the id counter (primarily useful in tests)."""
    global _request_counter
    _request_counter = value


def _jsonable(value: Any) -> Any:
    if is_dataclass(value) and not isinstance(value, type):
        return asdict(value)
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    return value


def _validate_id(value: Any) -> None:
    if not isinstance(value, str) or not _ID_RE.match(value):
        raise EnvelopeValidationError("Invalid request/response id")


def _validate_source(source: Any) -> None:
    if not isinstance(source, dict):
        raise EnvelopeValidationError("source must be an object")
    if set(source.keys()) != {"text", "rule", "match"}:
        raise EnvelopeValidationError(
            "source must contain only text, rule and match"
        )
    if not isinstance(source.get("text"), str):
        raise EnvelopeValidationError("source.text must be a string")
    if not isinstance(source.get("rule"), str):
        raise EnvelopeValidationError("source.rule must be a string")
    if source.get("match") not in ("exact", "smart", "fuzzy"):
        raise EnvelopeValidationError(
            "source.match must be 'exact', 'smart' or 'fuzzy'"
        )


@dataclass
class Request:
    """A validated backend request envelope."""

    v: int = 1
    type: str = "request"
    id: str = field(default_factory=next_request_id)
    intent: str = ""
    args: dict[str, Any] = field(default_factory=dict)
    source: dict[str, str] = field(
        default_factory=lambda: {"text": "", "rule": "", "match": "exact"}
    )
    confirm: bool = False

    def __post_init__(self) -> None:
        self.validate()

    def validate(self) -> None:
        if self.v != 1:
            raise EnvelopeValidationError("Unsupported envelope version")
        if self.type != "request":
            raise EnvelopeValidationError("type must be 'request'")
        _validate_id(self.id)
        if not isinstance(self.intent, str) or not self.intent:
            raise EnvelopeValidationError("intent must be a non-empty string")
        if not isinstance(self.confirm, bool):
            raise EnvelopeValidationError("confirm must be a boolean")
        _validate_source(self.source)
        try:
            self.args = validate_arguments(self.intent, self.args)
        except RegistryError as exc:
            raise EnvelopeValidationError(str(exc), exc.code) from exc

    def to_dict(self) -> dict[str, Any]:
        return {
            "v": self.v,
            "type": self.type,
            "id": self.id,
            "intent": self.intent,
            "args": _jsonable(self.args),
            "source": {
                "text": self.source["text"],
                "rule": self.source["rule"],
                "match": self.source["match"],
            },
            "confirm": self.confirm,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Request":
        if not isinstance(data, dict):
            raise EnvelopeValidationError("Request must be an object")
        allowed = {"v", "type", "id", "intent", "args", "source", "confirm"}
        unknown = set(data.keys()) - allowed
        if unknown:
            raise EnvelopeValidationError("Unknown request fields")
        for required in ("v", "type", "id", "intent", "args", "source"):
            if required not in data:
                raise EnvelopeValidationError(
                    f"Missing request field: {required}",
                    code="missing_argument",
                )
        source = data.get("source")
        if (
            isinstance(source, dict)
            and source.get("match") == "fuzzy"
            and isinstance(source.get("text"), str)
        ):
            # A fuzzy envelope whose text already parses exactly is not fuzzy.
            from jarvis_foss.core.parser import ParseError, parse_command

            try:
                parsed = parse_command(source["text"])
            except ParseError:
                parsed = None
            if (
                parsed is not None
                and parsed.source.get("match") == "exact"
            ):
                raise EnvelopeValidationError(
                    "source.match 'fuzzy' not valid for exact text"
                )
        return cls(
            v=data["v"],
            type=data["type"],
            id=data["id"],
            intent=data["intent"],
            args=data["args"],
            source=data["source"],
            confirm=data.get("confirm", False),
        )


@dataclass
class Response:
    """A validated backend response envelope."""

    id: str
    intent: str
    ok: bool
    data: Any = None
    error: dict[str, Any] | None = None
    v: int = 1
    type: str = "response"

    def __post_init__(self) -> None:
        self.validate()

    def validate(self) -> None:
        if self.v != 1:
            raise EnvelopeValidationError("Unsupported envelope version")
        if self.type != "response":
            raise EnvelopeValidationError("type must be 'response'")
        _validate_id(self.id)
        if not isinstance(self.intent, str):
            raise EnvelopeValidationError("intent must be a string")
        if not isinstance(self.ok, bool):
            raise EnvelopeValidationError("ok must be a boolean")
        if self.ok:
            if self.error is not None:
                raise EnvelopeValidationError(
                    "error must be null when ok is true"
                )
        else:
            err = self.error
            if not isinstance(err, dict):
                raise EnvelopeValidationError(
                    "error must be an object when ok is false"
                )
            if set(err.keys()) != {"code", "message", "hint"}:
                raise EnvelopeValidationError(
                    "error must contain only code, message and hint"
                )
            if err.get("code") not in _VALID_ERROR_CODES:
                raise EnvelopeValidationError("Invalid error code")
            if not isinstance(err.get("message"), str):
                raise EnvelopeValidationError("error.message must be a string")
            if err.get("hint") is not None and not isinstance(
                err.get("hint"), str
            ):
                raise EnvelopeValidationError(
                    "error.hint must be a string or null"
                )

    def to_dict(self) -> dict[str, Any]:
        return {
            "v": self.v,
            "type": self.type,
            "id": self.id,
            "intent": self.intent,
            "ok": self.ok,
            "data": _jsonable(self.data),
            "error": (
                {
                    "code": self.error["code"],
                    "message": self.error["message"],
                    "hint": self.error.get("hint"),
                }
                if self.error is not None
                else None
            ),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Response":
        if not isinstance(data, dict):
            raise EnvelopeValidationError("Response must be an object")
        required = {"v", "type", "id", "intent", "ok", "data", "error"}
        if set(data.keys()) != required:
            raise EnvelopeValidationError(
                "Response must contain exactly "
                "v, type, id, intent, ok, data and error"
            )
        return cls(
            v=data["v"],
            type=data["type"],
            id=data["id"],
            intent=data["intent"],
            ok=data["ok"],
            data=data["data"],
            error=data["error"],
        )

    @property
    def message(self) -> str:
        from jarvis_foss.core.responder import render_response

        return render_response(self)

    @property
    def action(self) -> str | None:
        if isinstance(self.data, dict):
            action = self.data.get("action")
            if isinstance(action, str):
                return action
        return None

    @property
    def battery(self):
        from jarvis_foss.core.models import BatteryInfo

        if not self.ok or not isinstance(self.data, dict):
            return None
        if "percentage" not in self.data:
            return None
        return BatteryInfo(
            percentage=int(self.data.get("percentage", 0)),
            status=str(self.data.get("status", "UNKNOWN")),
            temperature=self.data.get("temperature"),
            health=self.data.get("health"),
        )


__all__ = [
    "ERROR_CODES",
    "EnvelopeValidationError",
    "Request",
    "Response",
    "next_request_id",
    "reset_request_counter",
]
