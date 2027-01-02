"""Async router validating Request envelopes and dispatching to a Platform.

Always returns a Response envelope; never raises on user/platform errors.
App commands (/help, /clear, /exit) are handled by the TUI and never reach
this router.
"""

from __future__ import annotations

from dataclasses import asdict, is_dataclass
from typing import Any

from jarvis_foss.core.contacts import (
    Contact,
    PhoneNumberError,
    contacts_from_entries,
    format_contact_confirmation,
    format_sms_confirmation,
    looks_like_phone_number,
    match_contacts,
    normalize_phone_number,
    pick_contact,
)
from jarvis_foss.core.envelope import (
    EnvelopeValidationError,
    Request,
    Response,
    next_request_id,
)
from jarvis_foss.core.local_model import (
    READ_ONLY_INTENTS,
    LocalModelClient,
    LocalModelError,
    ModelCall,
    is_negated_request,
    validate_model_call,
)
from jarvis_foss.core.nlu.fuzzy import correct_typos
from jarvis_foss.core.parser import (
    ParseError,
    format_sms_message,
    parse_command,
)
from jarvis_foss.core.responder import (
    SMS_MESSAGE_PROMPT,
    WHATSAPP_UNAVAILABLE,
    build_error,
    build_invalid_request_error,
    build_parse_error,
    build_platform_error,
    build_unexpected_error,
    build_volume_max_error,
    describe_model_action,
    followup_prompt,
    format_cancelled,
    format_fuzzy_confirmation,
    format_model_confirmation,
    format_sms_sent,
)
from jarvis_foss.core.session import (
    ContactChoices,
    ContactConfirmation,
    ConversationSession,
    FuzzyConfirmation,
    MessengerPrompt,
    ModelConfirmation,
    SmsDraft,
    classify_followup,
    is_cancel,
    is_direct_fuzzy,
    is_yes,
    is_yes_or_y,
    resolve_followup,
)
from jarvis_foss.platforms.base import Platform, PlatformError

#: Labels shared by contact lookup/confirmation.
_CONTACT_ACTION_LABELS = {
    "call": "Call",
    "sms": "Send SMS",
}


def _contact_confirmation_message(
    action: str, contact: Contact, message: str = ""
) -> str:
    if action == "sms":
        return format_sms_confirmation(contact, message)
    label = _CONTACT_ACTION_LABELS.get(action, action.title())
    return format_contact_confirmation(label, contact)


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


def _relative_volume_spec(request: Request) -> tuple[str, int | None] | None:
    rule = str(request.source.get("rule", ""))
    prefix = "volume.set.relative:"
    if not rule.startswith(prefix):
        return None
    parts = rule[len(prefix):].split(":")
    mode = parts[0]
    if mode == "percent" and len(parts) == 2:
        try:
            return mode, int(parts[1])
        except ValueError:
            return None
    if mode in ("half", "max") and len(parts) == 1:
        return mode, None
    return None


def _stream_max_volume(volume_data: Any, stream: str) -> int | None:
    entries = None
    if isinstance(volume_data, dict):
        entries = volume_data.get("streams")
    elif isinstance(volume_data, list):
        entries = volume_data

    if isinstance(entries, list):
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            name = str(entry.get("stream", "")).lower()
            if name != stream:
                continue
            try:
                return int(entry.get("max_volume"))
            except (TypeError, ValueError):
                return None

    if isinstance(volume_data, str):
        for line in volume_data.splitlines():
            if ":" not in line or "/" not in line:
                continue
            name, rest = line.split(":", 1)
            if name.strip().lower() != stream:
                continue
            tail = rest.strip().split("/", 1)[1].strip()
            first = tail.split()[0] if tail else ""
            try:
                return int(first)
            except ValueError:
                return None
    return None


def _resolve_relative_level(
    mode: str, percent: int | None, max_volume: int
) -> int:
    if mode == "max":
        return max_volume
    if mode == "half":
        return (max_volume + 1) // 2
    if mode == "percent":
        value = percent or 0
        return (value * max_volume + 50) // 100
    return max_volume


#: Intents whose dispatch already asks for its own yes/y confirmation.
_MODEL_BUILTIN_CONFIRMED_INTENTS = frozenset(
    {
        "call.request",
        "sms.request",
        "message.request",
        "whatsapp.request",
    }
)


class CommandRouter:
    """Routes validated Request envelopes to the active Platform."""

    def __init__(
        self,
        platform: Platform,
        default_messenger: str = "ask",
        *,
        local_model_enabled: bool = False,
        local_model_client: Any | None = None,
    ) -> None:
        self._platform = platform
        self._session = ConversationSession()
        self._last_request: Request | None = None
        self._default_messenger = "ask"
        self.default_messenger = default_messenger
        self._local_model_enabled = bool(local_model_enabled)
        self._local_model_client = local_model_client
        self._model_start_callback: Any | None = None
        self._model_end_callback: Any | None = None
        self._last_model_load_seconds: float | None = None
        self._last_model_request_seconds: float | None = None

    @property
    def default_messenger(self) -> str:
        return self._default_messenger

    @default_messenger.setter
    def default_messenger(self, value: str) -> None:
        self._default_messenger = "sms" if value == "sms" else "ask"

    def set_default_messenger(self, value: str) -> None:
        self.default_messenger = value

    @property
    def local_model_enabled(self) -> bool:
        return self._local_model_enabled

    @local_model_enabled.setter
    def local_model_enabled(self, value: bool) -> None:
        self._local_model_enabled = bool(value)

    def set_local_model_enabled(self, value: bool) -> None:
        self.local_model_enabled = value

    @property
    def local_model_client(self) -> Any | None:
        return self._local_model_client

    @local_model_client.setter
    def local_model_client(self, client: Any | None) -> None:
        self._local_model_client = client

    def set_local_model_callbacks(
        self, on_start: Any | None = None, on_end: Any | None = None
    ) -> None:
        """Register UI callbacks fired around local-model requests."""
        self._model_start_callback = on_start
        self._model_end_callback = on_end

    def _notify_model_start(self) -> None:
        callback = self._model_start_callback
        if callback is not None:
            try:
                callback()
            except Exception:
                pass

    def _notify_model_end(self) -> None:
        callback = self._model_end_callback
        if callback is not None:
            try:
                callback()
            except Exception:
                pass

    def _get_local_model_client(self) -> Any:
        if self._local_model_client is None:
            self._local_model_client = LocalModelClient()
        return self._local_model_client

    async def close_local_model(self) -> None:
        """Stop the idle/active local model server, if one was created."""
        client = self._local_model_client
        if client is None:
            return
        close = getattr(client, "close", None) or getattr(
            client, "aclose", None
        )
        if close is None:
            return
        try:
            result = close()
            if hasattr(result, "__await__"):
                await result
        except Exception:
            pass

    async def shutdown(self) -> None:
        """Release background resources (called when the app exits)."""
        await self.close_local_model()

    @property
    def session(self) -> ConversationSession:
        """Conversation state for follow-ups and typo confirmations."""
        return self._session

    @property
    def last_request(self) -> Request | None:
        """The request executed by the most recent execute_raw call."""
        return self._last_request

    @property
    def last_model_load_seconds(self) -> float | None:
        """Local-model load/start time for the most recent request."""
        return self._last_model_load_seconds

    @property
    def last_model_request_seconds(self) -> float | None:
        """Local-model completion time for the most recent request."""
        return self._last_model_request_seconds

    def clear_session(self) -> None:
        """Drop any pending follow-up or confirmation (/clear)."""
        self._session.clear()
        self._last_request = None

    reset_session = clear_session

    def cancel_pending(self) -> Response | None:
        """Cancel the pending messenger choice (Esc in the menu)."""
        if self._session.messenger_prompt is None:
            return None
        self._session.clear()
        return self._session_response("session.cancel", format_cancelled())

    @staticmethod
    def _session_response(intent: str, message: str) -> Response:
        return _make_response(
            next_request_id(),
            intent,
            True,
            data={"message": message},
        )

    @staticmethod
    def _parse_error_response(exc: ParseError) -> Response:
        return _make_response(
            next_request_id(),
            "",
            False,
            error=build_parse_error(exc),
        )

    async def _start_sms_request(
        self, target: str, message: str | None
    ) -> Response:
        """Ask for a missing SMS message or resolve the contact to confirm."""
        if message is None:
            self._session.set_sms_draft(SmsDraft(target))
            return self._session_response(
                "session.followup", SMS_MESSAGE_PROMPT
            )
        return await self._start_contact_action(
            "sms", target, message=message
        )

    async def _start_sms_request_safely(
        self, target: str, message: str | None
    ) -> Response:
        """Start an SMS request outside dispatch, returning safe errors."""
        try:
            return await self._start_sms_request(target, message)
        except PlatformError as exc:
            return _make_response(
                next_request_id(),
                "sms.request",
                False,
                error=build_platform_error(exc),
            )
        except Exception as exc:
            return _make_response(
                next_request_id(),
                "sms.request",
                False,
                error=build_unexpected_error("sms.request", exc),
            )

    @staticmethod
    def _whatsapp_unavailable(request_id: Any = None) -> Response:
        """Return the offline WhatsApp placeholder without touching a platform."""
        return _make_response(
            request_id if request_id is not None else next_request_id(),
            "whatsapp.request",
            False,
            error=build_error("failed", WHATSAPP_UNAVAILABLE),
        )

    async def _execute_or_confirm(
        self, raw: str, request: Request
    ) -> Response:
        if (
            request.source.get("match") == "fuzzy"
            and not is_direct_fuzzy(request)
        ):
            text = raw.strip()
            correction = correct_typos(text)
            label = (
                correction.corrected_text
                if correction is not None
                else text
            )
            self._session.set_confirmation(
                FuzzyConfirmation(
                    request=request,
                    corrected_text=label,
                    original_text=text,
                )
            )
            return self._session_response(
                "session.confirm", format_fuzzy_confirmation(label)
            )
        return await self.execute(request)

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
        self._last_request = request
        return await self._dispatch(request)

    async def dispatch(self, request: Request) -> Response:
        """Dispatch an already-constructed Request after validating it."""
        return await self.execute(request)

    async def execute_raw(self, raw: str) -> Response:
        """Parse raw typed text into a Request and execute it.

        Pending follow-up questions and typo confirmations consume the next
        line before normal parsing. A parse error becomes an error Response.
        """
        stripped = raw.strip()
        self._last_request = None
        self._last_model_load_seconds = None
        self._last_model_request_seconds = None
        if stripped.startswith("/"):
            name = stripped.lstrip("/").strip().split()
            if name and name[0].lower() == "clear":
                self._session.clear()

        if self._session.messenger_prompt is not None:
            prompt = self._session.messenger_prompt
            if is_cancel(raw):
                self._session.clear()
                return self._session_response(
                    "session.cancel", format_cancelled()
                )
            choice = raw.strip().casefold()
            if choice == "sms":
                self._session.clear()
                return await self._start_sms_request_safely(
                    prompt.target, prompt.message or None
                )
            if choice == "whatsapp":
                self._session.clear()
                return self._whatsapp_unavailable()
            self._session.clear()
            return self._session_response(
                "session.cancel", format_cancelled()
            )

        if self._session.contact_confirmation is not None:
            pending = self._session.contact_confirmation
            if is_yes_or_y(raw):
                self._session.clear()
                return await self._execute_confirmed_contact(pending)
            # Only "yes" or "y" dials; anything else cancels.
            self._session.clear()
            return self._session_response(
                "session.cancel", format_cancelled()
            )

        if self._session.contact_choices is not None:
            pending_choices = self._session.contact_choices
            if is_cancel(raw):
                self._session.clear()
                return self._session_response(
                    "session.cancel", format_cancelled()
                )
            picked = pick_contact(pending_choices.contacts, raw)
            if picked is not None:
                self._session.clear()
                self._session.set_contact_confirmation(
                    ContactConfirmation(
                        pending_choices.action,
                        picked,
                        pending_choices.message,
                    )
                )
                return self._session_response(
                    "session.confirm",
                    _contact_confirmation_message(
                        pending_choices.action,
                        picked,
                        pending_choices.message,
                    ),
                )
            self._session.clear()
            # Not a valid choice: fall through and handle it normally.

        if self._session.sms_draft is not None:
            draft = self._session.sms_draft
            if is_cancel(raw):
                self._session.clear()
                return self._session_response(
                    "session.cancel", format_cancelled()
                )
            message = format_sms_message(raw)
            if not message:
                return self._session_response(
                    "session.followup", SMS_MESSAGE_PROMPT
                )
            self._session.clear()
            return await self._start_sms_request_safely(
                draft.target, message
            )

        if self._session.model_confirmation is not None:
            pending = self._session.model_confirmation
            self._session.clear()
            if is_yes_or_y(raw):
                return await self.execute(pending.request)
            return self._session_response(
                "session.cancel", format_cancelled()
            )

        if self._session.confirmation is not None:
            if is_cancel(raw):
                self._session.clear()
                return self._session_response(
                    "session.cancel", format_cancelled()
                )
            if is_yes(raw):
                request = self._session.confirmation.request
                self._session.clear()
                return await self.execute(request)
            try:
                request = parse_command(raw)
            except ParseError as exc:
                return self._parse_error_response(exc)
            self._session.clear()
            return await self._execute_or_confirm(raw, request)

        if self._session.followup is not None:
            if is_cancel(raw):
                self._session.clear()
                return self._session_response(
                    "session.cancel", format_cancelled()
                )
            followup = self._session.followup
            request = resolve_followup(followup, raw)
            if request is not None:
                self._session.clear()
                return await self.execute(request)
            try:
                request = parse_command(raw)
            except ParseError as exc:
                return self._parse_error_response(exc)
            self._session.clear()
            return await self._execute_or_confirm(raw, request)

        try:
            request = parse_command(raw)
        except ParseError as exc:
            followup = classify_followup(raw)
            if followup is not None:
                self._session.set_followup(followup)
                return self._session_response(
                    "session.followup",
                    followup_prompt(followup.kind),
                )
            fallback = await self._try_local_model(raw, exc)
            if fallback is not None:
                return fallback
            return self._parse_error_response(exc)
        return await self._execute_or_confirm(raw, request)

    async def _try_local_model(
        self, raw: str, original_error: ParseError
    ) -> Response | None:
        """Ask the local model only after the deterministic parser failed."""
        if not self._local_model_enabled:
            return None
        stripped = raw.strip()
        if not stripped or stripped.startswith("/"):
            return None
        if is_negated_request(stripped):
            return None

        client = self._get_local_model_client()
        query = getattr(client, "query", None) or getattr(client, "ask", None)
        if query is None:
            return _make_response(
                next_request_id(),
                "",
                False,
                error=build_error(
                    "failed", "Local model client cannot make requests."
                ),
            )
        self._notify_model_start()
        try:
            calls = await query(stripped)
        except LocalModelError as exc:
            message = str(exc)
            code = "timeout" if "timed out" in message.lower() else "failed"
            if "not found" in message.lower():
                code = "not_found"
            return _make_response(
                next_request_id(),
                "",
                False,
                error=build_error(code, message),
            )
        except Exception as exc:
            return _make_response(
                next_request_id(),
                "",
                False,
                error=build_error(
                    "failed", f"Local model error: {exc}"
                ),
            )
        finally:
            self._last_model_load_seconds = getattr(
                client, "last_load_seconds", None
            )
            self._last_model_request_seconds = getattr(
                client, "last_request_seconds", None
            )
            self._notify_model_end()

        if isinstance(calls, (dict, ModelCall)):
            calls = [calls]
        if not isinstance(calls, (list, tuple)) or len(calls) != 1:
            return None
        validated = validate_model_call(stripped, calls[0])
        if validated is None:
            return None
        intent, args = validated
        source_text = stripped
        if intent == "sms.request":
            source_text = "sms"
        elif intent == "message.request":
            source_text = "message"
        elif intent == "whatsapp.request":
            source_text = "whatsapp"
        try:
            request = Request(
                intent=intent,
                args=args,
                source={
                    "text": source_text,
                    "rule": "local.model",
                    "match": "smart",
                },
            )
        except EnvelopeValidationError:
            return None

        if intent in READ_ONLY_INTENTS:
            return await self.execute(request)
        if intent in _MODEL_BUILTIN_CONFIRMED_INTENTS:
            # Preserve the existing contact / SMS / messenger confirmation.
            return await self.execute(request)
        action = describe_model_action(intent, args)
        self._session.set_model_confirmation(
            ModelConfirmation(request=request, label=action)
        )
        return self._session_response(
            "session.confirm", format_model_confirmation(action)
        )

    @staticmethod
    def _take_hidden_message(request: Request) -> str | None:
        message = getattr(request, "_sms_message", None)
        if not isinstance(message, str) or not message.strip():
            message = None
        try:
            delattr(request, "_sms_message")
        except AttributeError:
            pass
        return message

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
                relative = _relative_volume_spec(request)
                rule = str(request.source.get("rule", ""))
                if relative is not None or rule.startswith(
                    "volume.set.relative:"
                ):
                    if relative is None:
                        self._last_request = None
                        return _make_response(
                            request.id,
                            intent,
                            False,
                            error=build_volume_max_error(stream),
                        )
                    mode, percent = relative
                    try:
                        volume_data = await self._platform.get_volume()
                    except Exception:
                        self._last_request = None
                        raise
                    max_volume = _stream_max_volume(volume_data, stream)
                    if max_volume is None:
                        self._last_request = None
                        return _make_response(
                            request.id,
                            intent,
                            False,
                            error=build_volume_max_error(stream),
                        )
                    level = _resolve_relative_level(
                        mode, percent, max_volume
                    )
                    request.args["level"] = level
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
            elif intent == "notifications.list":
                data = await self._platform.list_notifications()
            elif intent == "speech.say":
                await self._platform.speak(args["text"])
                data = {}
            elif intent == "speech.listen":
                result = await self._platform.speech_to_text()
                data = result if isinstance(result, dict) else {"text": result}
            elif intent == "wifi.get":
                data = await self._platform.get_wifi()
            elif intent == "wifi.scan":
                data = await self._platform.scan_wifi()
            elif intent == "wifi.set":
                enabled = bool(args["enabled"])
                result = await self._platform.set_wifi(enabled)
                data = (
                    result
                    if isinstance(result, dict)
                    else {"enabled": enabled}
                )
            elif intent == "wake.set":
                enabled = bool(args["enabled"])
                result = await self._platform.set_wake_lock(enabled)
                data = (
                    result
                    if isinstance(result, dict)
                    else {"enabled": enabled}
                )
            elif intent == "fingerprint.auth":
                result = await self._platform.fingerprint()
                data = result if isinstance(result, dict) else {}
            elif intent == "file.scan":
                result = await self._platform.scan_file(args["path"])
                if isinstance(result, dict):
                    data = result
                else:
                    data = {"output": str(result) if result is not None else ""}
            elif intent == "file.pick":
                result = await self._platform.pick_file(args.get("name"))
                if isinstance(result, dict):
                    data = result
                else:
                    data = {"path": result}
            elif intent == "camera.info":
                data = await self._platform.get_camera_info()
            elif intent == "audio.info":
                data = await self._platform.get_audio_info()
            elif intent == "sensor.list":
                data = await self._platform.list_sensors()
            elif intent in (
                "sensor.light",
                "sensor.compass",
                "sensor.accelerometer",
                "sensor.magnetometer",
            ):
                sensor = intent.split(".", 1)[1]
                data = await self._platform.read_sensor(sensor)
            elif intent == "network.status":
                data = await self._platform.get_network_status()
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
            elif intent == "contacts.list":
                result = await self._platform.list_contacts()
                data = result if isinstance(result, dict) else {"contacts": result}
            elif intent == "contacts.find":
                result = await self._platform.find_contacts(args["name"])
                data = result if isinstance(result, dict) else {"contacts": result}
            elif intent == "call.request":
                return await self._start_contact_action(
                    "call", str(args["target"])
                )
            elif intent == "sms.request":
                target = str(args["target"])
                message = self._take_hidden_message(request)
                # Never expose the target or message text in the envelope.
                request.source["text"] = "sms"
                return await self._start_sms_request(target, message)
            elif intent == "message.request":
                target = str(args["target"])
                message = self._take_hidden_message(request)
                request.source["text"] = "message"
                if self._default_messenger == "sms":
                    return await self._start_sms_request_safely(
                        target, message
                    )
                self._session.set_messenger_prompt(
                    MessengerPrompt(target, message or "")
                )
                return _make_response(
                    request.id,
                    "messenger.menu",
                    True,
                    data={"action": "messenger_menu"},
                )
            elif intent == "whatsapp.request":
                self._take_hidden_message(request)
                request.source["text"] = "whatsapp"
                return self._whatsapp_unavailable(request.id)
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

    async def _start_contact_action(
        self,
        action: str,
        target: str,
        message: str | None = None,
    ) -> Response:
        """Resolve a contact/number and ask before performing the action."""
        response_intent = (
            "sms.request" if action == "sms" else "phone.call"
        )
        sms_message = message if action == "sms" else ""
        cleaned_target = target.strip()

        if looks_like_phone_number(cleaned_target):
            try:
                number = normalize_phone_number(cleaned_target)
            except PhoneNumberError as exc:
                return _make_response(
                    next_request_id(),
                    response_intent,
                    False,
                    error=build_error("invalid_argument", str(exc)),
                )
            contact = Contact(name="", number=number)
            self._session.set_contact_confirmation(
                ContactConfirmation(action, contact, sms_message or "")
            )
            return self._session_response(
                "session.confirm",
                _contact_confirmation_message(
                    action, contact, sms_message or ""
                ),
            )

        if any(char in cleaned_target for char in ("*", "#", ",")):
            return _make_response(
                next_request_id(),
                response_intent,
                False,
                error=build_error(
                    "invalid_argument",
                    "Invalid phone number: *, # and commas are not allowed.",
                ),
            )

        result = await self._platform.list_contacts()
        contacts = contacts_from_entries(result)
        match = match_contacts(contacts, cleaned_target)
        if match.status == "none":
            return _make_response(
                next_request_id(),
                response_intent,
                False,
                error=build_error(
                    "not_found",
                    f"No contact found for {cleaned_target}.",
                ),
            )
        if match.status == "multiple":
            self._session.set_contact_choices(
                ContactChoices(action, match.contacts, sms_message or "")
            )
            lines = ["Multiple contacts found:"]
            for index, contact in enumerate(match.contacts, start=1):
                lines.append(
                    f"{index}. {contact.display_name}: {contact.number}"
                )
            lines.append("Reply with a number to pick.")
            return self._session_response(
                "session.choice", "\n".join(lines)
            )

        contact = match.contacts[0]
        self._session.set_contact_confirmation(
            ContactConfirmation(action, contact, sms_message or "")
        )
        return self._session_response(
            "session.confirm",
            _contact_confirmation_message(
                action, contact, sms_message or ""
            ),
        )

    async def _execute_confirmed_contact(
        self, pending: ContactConfirmation
    ) -> Response:
        """Run a confirmed contact action (phone call or SMS)."""
        action = pending.action
        contact = pending.contact
        response_intent = (
            "sms.request" if action == "sms" else "phone.call"
        )
        try:
            if action == "call":
                await self._platform.call_number(contact.number)
                data = {"name": contact.display_name}
            elif action == "sms":
                message = pending.message
                await self._platform.send_sms(contact.number, message)
                success_line = format_sms_sent(contact.display_name)
                await self._platform.notify(
                    f"{success_line}\n{message}"
                )
                data = {"name": contact.display_name}
            else:
                return _make_response(
                    next_request_id(),
                    "phone.call",
                    False,
                    error=build_invalid_request_error(
                        f"unknown contact action {action}"
                    ),
                )
        except PlatformError as exc:
            return _make_response(
                next_request_id(),
                response_intent,
                False,
                error=build_platform_error(exc),
            )
        except Exception as exc:
            return _make_response(
                next_request_id(),
                response_intent,
                False,
                error=build_unexpected_error(response_intent, exc),
            )
        return _make_response(
            next_request_id(),
            response_intent,
            True,
            data=data,
        )


__all__ = ["CommandRouter"]
