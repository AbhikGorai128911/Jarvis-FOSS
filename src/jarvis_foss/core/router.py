"""Async router validating Request envelopes and dispatching to a Platform.

Always returns a Response envelope; never raises on user/platform errors.
App commands (/help, /clear, /exit) are handled by the TUI and never reach
this router.
"""

from __future__ import annotations

from dataclasses import asdict, is_dataclass
from typing import Any

from jarvis_foss.core.envelope import (
    EnvelopeValidationError,
    Request,
    Response,
    next_request_id,
)
from jarvis_foss.core.parser import ParseError, parse_command
from jarvis_foss.core.responder import (
    build_error,
    build_invalid_request_error,
    build_parse_error,
    build_platform_error,
    build_unexpected_error,
)
from jarvis_foss.platforms.base import Platform, PlatformError


def _make_response(
    request_id: Any,
    intent: Any,
    ok: bool,
    data: Any = None,
    error: dict[str, Any] | None = None,
) -> Response:
    safe_intent = intent if isinstance(intent, str) else ""
    try:
        return Response(
            id=request_id,
            intent=safe_intent,
            ok=ok,
            data=data,
            error=error,
        )
    except EnvelopeValidationError:
        return Response(
            id=next_request_id(),
            intent=safe_intent,
            ok=ok,
            data=data,
            error=error,
        )


def _data(value: Any) -> Any:
    if is_dataclass(value) and not isinstance(value, type):
        return asdict(value)
    return value


class CommandRouter:
    """Routes validated Request envelopes to the active Platform."""

    def __init__(self, platform: Platform) -> None:
        self._platform = platform

    async def execute(self, request: Request) -> Response:
        """Validate and execute a Request envelope, always returning a Response."""
        if not isinstance(request, Request):
            return _make_response(
                next_request_id(),
                "",
                False,
                error=build_invalid_request_error(
                    "expected a Request envelope"
                ),
            )
        try:
            request.validate()
        except EnvelopeValidationError as exc:
            return _make_response(
                request.id,
                request.intent,
                False,
                error=build_error(exc.code, str(exc)),
            )
        return await self._dispatch(request)

    async def dispatch(self, request: Request) -> Response:
        """Dispatch an already-constructed Request after validating it."""
        return await self.execute(request)

    async def execute_raw(self, raw: str) -> Response:
        """Parse raw typed text into a Request and execute it.

        A parse error becomes an error Response.
        """
        try:
            request = parse_command(raw)
        except ParseError as exc:
            return _make_response(
                next_request_id(),
                "",
                False,
                error=build_parse_error(exc),
            )
        return await self.execute(request)

    async def _dispatch(self, request: Request) -> Response:
        intent = request.intent
        args = request.args
        try:
            if intent == "battery.get":
                info = await self._platform.get_battery()
                data = _data(info)
            elif intent == "torch.set":
                enabled = bool(args["enabled"])
                await self._platform.set_torch(enabled)
                data = {"enabled": enabled}
            elif intent == "clipboard.get":
                result = await self._platform.get_clipboard()
                data = result if isinstance(result, dict) else {"text": result}
            elif intent == "clipboard.set":
                await self._platform.set_clipboard(args["text"])
                data = {}
            elif intent == "volume.get":
                data = await self._platform.get_volume()
            elif intent == "volume.set":
                stream = args["stream"]
                level = int(args["level"])
                await self._platform.set_volume(stream, level)
                data = {"stream": stream, "level": level}
            elif intent == "brightness.set":
                level = int(args["level"])
                await self._platform.set_brightness(level)
                data = {"level": level}
            elif intent == "vibrate":
                seconds = int(args.get("seconds", 1))
                await self._platform.vibrate(seconds)
                data = {"seconds": seconds}
            elif intent == "toast.show":
                await self._platform.toast(args["text"])
                data = {}
            elif intent == "notification.show":
                await self._platform.notify(args["text"])
                data = {}
            elif intent == "speech.say":
                await self._platform.speak(args["text"])
                data = {}
            elif intent == "speech.listen":
                result = await self._platform.speech_to_text()
                data = result if isinstance(result, dict) else {"text": result}
            elif intent == "wifi.get":
                data = await self._platform.get_wifi()
            elif intent == "location.get":
                data = await self._platform.get_location()
            elif intent == "photo.take":
                result = await self._platform.take_photo(args["camera"])
                data = result if isinstance(result, dict) else {"path": result}
            elif intent == "record.start":
                data = await self._platform.record_audio("start")
            elif intent == "record.stop":
                data = await self._platform.record_audio("stop")
            elif intent == "media.play":
                result = await self._platform.play_media(args["path"], "play")
                if isinstance(result, dict):
                    data = result
                elif isinstance(result, str):
                    data = {"output": result}
                else:
                    data = {"status": "ready"}
            elif intent in ("media.pause", "media.resume", "media.stop"):
                action = intent.split(".", 1)[1]
                result = await self._platform.media_pause_resume_stop(action)
                if isinstance(result, dict):
                    data = result
                elif isinstance(result, str):
                    data = {"action": action, "output": result}
                else:
                    data = {"action": action, "output": ""}
            elif intent == "file.share":
                await self._platform.share_file(args["path"])
                data = {}
            elif intent == "file.open":
                result = await self._platform.open_file(args["path"])
                data = result if isinstance(result, dict) else {}
            elif intent == "dialog.ask":
                result = await self._platform.show_dialog(args["question"])
                if isinstance(result, dict):
                    data = result
                elif isinstance(result, str):
                    data = {
                        "cancelled": result == "Cancelled",
                        "text": result,
                    }
                else:
                    data = {"cancelled": True, "text": ""}
            else:
                return _make_response(
                    request.id,
                    intent,
                    False,
                    error=build_invalid_request_error(
                        f"unknown intent {intent}"
                    ),
                )
        except PlatformError as exc:
            return _make_response(
                request.id,
                intent,
                False,
                error=build_platform_error(exc),
            )
        except Exception as exc:
            return _make_response(
                request.id,
                intent,
                False,
                error=build_unexpected_error(intent, exc),
            )
        return _make_response(request.id, intent, True, data=data)


__all__ = ["CommandRouter"]
