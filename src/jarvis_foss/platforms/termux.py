"""Termux platform implementation backed by Termux:API.

Subprocesses are killed on timeout. Clear, user-facing errors mention both
the ``termux-api`` Python package and the Termux:API Android app.
"""

from __future__ import annotations

import asyncio
import json
import re
import shutil
import os
from datetime import datetime
from typing import Any

from jarvis_foss.core.contacts import (
    PhoneNumberError,
    normalize_phone_number,
)
from jarvis_foss.core.models import BatteryInfo
from jarvis_foss.platforms.base import (
    MissingTermuxAPIError,
    Platform,
    PlatformError,
)

TIMEOUT_SECONDS = 10.0
#: Base directory for Jarvis media (outside the repo).
_MEDIA_ROOT = os.path.expanduser("~/jarvis-media")

#: Sensor readings can take a little while to settle on the first sample.
_SENSOR_READ_TIMEOUT_SECONDS = 15.0
_SENSOR_CLEANUP_TIMEOUT_SECONDS = 5.0

#: Rules for picking the real sensor name from ``termux-sensor -l``.
#: Names differ per phone/model, so discovery matches tokens/substrings and
#: the real discovered name (never a category shortcut) is passed to ``-s``.
_SENSOR_RULES = {
    "light": {
        "tokens": ("als", "light", "lux", "lightsensor"),
        "substrings": ("light", "lux", "stk3a8x_als"),
        "exclude": (),
    },
    "compass": {
        "tokens": ("orientation",),
        "substrings": ("orientation",),
        "exclude": (),
    },
    "accelerometer": {
        "tokens": ("acc", "accel", "accelerometer", "accelerometers"),
        "substrings": ("accelerometer", "accel"),
        "exclude": (
            "uncali",
            "uncalibrated",
            "linear",
            "gravity",
            "step",
            "gyro",
        ),
    },
    "magnetometer": {
        "tokens": ("mag", "magnet", "magnetic", "magnetometer", "magnetometers"),
        "substrings": ("magnet", "qmc", "akm", "ak099", "mmc", "bmm"),
        "exclude": ("uncali", "uncalibrated"),
    },
}

#: Pick waits for the user to choose a file and for it to finish writing.
_PICK_TIMEOUT_SECONDS = 120.0
_PICK_STABLE_SECONDS = 2.0
_PICK_POLL_INTERVAL = 1.0

#: All Termux:API binaries this platform depends on.
_TERMUX_API_TOOLS = (
    "termux-battery-status",
    "termux-torch",
    "termux-clipboard-get",
    "termux-clipboard-set",
    "termux-volume",
    "termux-brightness",
    "termux-vibrate",
    "termux-toast",
    "termux-notification",
    "termux-notification-list",
    "termux-tts-speak",
    "termux-wifi-connectioninfo",
    "termux-wifi-enable",
    "termux-wifi-scaninfo",
    "termux-location",
    "termux-fingerprint",
    "termux-wake-lock",
    "termux-wake-unlock",
    "termux-camera-photo",
    "termux-camera-info",
    "termux-audio-info",
    "termux-sensor",
    "termux-telephony-deviceinfo",
    "termux-microphone-record",
    "termux-speech-to-text",
    "termux-media-scan",
    "termux-storage-get",
    "termux-share",
    "termux-open",
    "termux-dialog",
    "termux-media-player",
    "termux-contact-list",
    "termux-telephony-call",
    "termux-sms-send",
)

# Slow commands need longer timeouts so they don't freeze the UI.
# termux-notification-list takes about 2 seconds on typical devices.
_SLOW_TIMEOUTS = {
    "termux-location": 15.0,
    "termux-fingerprint": 60.0,
    "termux-notification-list": 10.0,
    "termux-tts-speak": 10.0,
    "termux-speech-to-text": 30.0,
    "termux-dialog": 120.0,
}

#: Common package names mapped to readable app names. Everything else is
#: derived from the last meaningful part of the package name (first letter
#: capitalised; generic trailing parts such as "android" or "app" skipped).
_COMMON_APPS = {
    "com.whatsapp": "WhatsApp",
    "com.whatsapp.w4b": "WhatsApp Business",
    "org.telegram.messenger": "Telegram",
    "org.threema.messenger": "Threema",
    "com.google.android.gm": "Gmail",
    "com.android.chrome": "Chrome",
    "org.mozilla.firefox": "Firefox",
    "com.android.mms": "Messages",
    "com.google.android.apps.messages": "Messages",
    "com.facebook.orca": "Messenger",
    "com.instagram.android": "Instagram",
    "com.miui.securitycenter": "Security",
    "com.slack": "Slack",
    "com.discord": "Discord",
    "com.spotify.music": "Spotify",
    "com.android.settings": "Settings",
    "com.termux": "Termux",
}


def _sensor_tokens(name: str) -> set[str]:
    return {part for part in re.split(r"[^a-z0-9]+", name.casefold()) if part}


def _sensor_name_matches(name: str, category: str) -> bool:
    rule = _SENSOR_RULES[category]
    lowered = name.casefold()
    if any(bad in lowered for bad in rule["exclude"]):
        return False
    tokens = _sensor_tokens(lowered)
    if any(token in tokens for token in rule["tokens"]):
        return True
    return any(part in lowered for part in rule["substrings"])


def _pick_sensor_name(category: str, names: list[str]) -> str | None:
    for name in names:
        if _sensor_name_matches(name, category):
            return name
    if category == "compass":
        # Some devices only expose a rotation vector instead of "orientation".
        for name in names:
            lowered = name.casefold()
            if "geomagnetic" in lowered or "game" in lowered:
                continue
            tokens = _sensor_tokens(lowered)
            if "rotation" in tokens and "vector" in tokens:
                return name
        for name in names:
            if "compass" in _sensor_tokens(name.casefold()):
                return name
    return None


class TermuxPlatform(Platform):
    """Platform backed by Termux:API binaries."""

    def __init__(self) -> None:
        self._missing_tools = [
            tool for tool in _TERMUX_API_TOOLS if shutil.which(tool) is None
        ]
        #: Path of the recording started by record_audio("start"), if any.
        self._recording_file: str | None = None

    def _ensure_tools_available(self) -> None:
        if self._missing_tools:
            raise MissingTermuxAPIError(
                code="tool_missing",
                details={
                    "kind": "missing_tools",
                    "missing": list(self._missing_tools),
                },
            )

    @staticmethod
    def _error_code_for_detail(detail: str) -> str:
        lowered = detail.lower()
        if "permission" in lowered or "denied" in lowered:
            return "permission_missing"
        return "failed"

    @staticmethod
    def _clean_path(file_path: str) -> str:
        """Resolve a user-supplied path the same way for file commands."""
        expanded = os.path.expanduser(file_path)
        if os.path.exists(expanded):
            return expanded
        # Strip matching quotes around the whole path first.
        if (
            len(expanded) >= 2
            and expanded[0] == expanded[-1]
            and expanded[0] in ("'", '"')
        ):
            expanded = os.path.expanduser(expanded[1:-1])
            if os.path.exists(expanded):
                return expanded
        # Otherwise strip matching quotes around individual path parts.
        parts = expanded.split(os.sep)
        cleaned_parts = []
        for part in parts:
            if len(part) >= 2 and (
                (part[0] == part[-1] == '"')
                or (part[0] == part[-1] == "'")
            ):
                cleaned_parts.append(part[1:-1])
            else:
                cleaned_parts.append(part)
        return os.path.expanduser(os.sep.join(cleaned_parts))

    async def _run(
        self,
        *args: str,
        timeout: float = TIMEOUT_SECONDS,
        expect_json: bool = True,
        stdin: str | bytes | None = None,
    ) -> Any:
        self._ensure_tools_available()

        kwargs: dict[str, Any] = {
            "stdout": asyncio.subprocess.PIPE,
            "stderr": asyncio.subprocess.PIPE,
        }
        if stdin is not None:
            kwargs["stdin"] = asyncio.subprocess.PIPE
        proc = await asyncio.create_subprocess_exec(*args, **kwargs)

        try:
            if stdin is None:
                communicate = proc.communicate()
            else:
                payload = (
                    stdin.encode("utf-8")
                    if isinstance(stdin, str)
                    else stdin
                )
                communicate = proc.communicate(input=payload)
            stdout, stderr = await asyncio.wait_for(
                communicate, timeout=timeout
            )
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            missing = " ".join(args)
            raise MissingTermuxAPIError(
                code="timeout",
                details={
                    "kind": "timeout",
                    "timeout": timeout,
                    "command": missing,
                },
            )

        if proc.returncode != 0:
            detail = stderr.decode(errors="replace").strip() or stdout.decode(
                errors="replace"
            ).strip()
            raise PlatformError(
                code=self._error_code_for_detail(detail),
                details={
                    "kind": "command_failed",
                    "returncode": proc.returncode,
                    "command": args[0],
                    "detail": detail,
                },
            )

        text = stdout.decode(errors="replace").strip()
        if expect_json:
            try:
                data = json.loads(text) if text else {}
            except json.JSONDecodeError:
                raise PlatformError(
                    code="failed",
                    details={
                        "kind": "invalid_json",
                        "command": args[0],
                        "text": text,
                    },
                )
            if isinstance(data, dict) and "error" in data:
                error_text = str(data["error"])
                raise PlatformError(
                    code=self._error_code_for_detail(error_text),
                    details={
                        "kind": "json_error",
                        "command": args[0],
                        "error": data["error"],
                    },
                )
            return data
        return text

    async def get_battery(self) -> BatteryInfo:
        data = await self._run("termux-battery-status")
        assert isinstance(data, dict)
        return BatteryInfo(
            percentage=int(data.get("percentage", 0)),
            status=str(data.get("status", "UNKNOWN")),
            temperature=self._to_float(data.get("temperature")),
            health=str(data.get("health", "UNKNOWN")),
        )

    async def set_torch(self, enabled: bool) -> dict:
        await self._run("termux-torch", "on" if enabled else "off")
        return {"enabled": enabled}

    async def set_wake_lock(self, enabled: bool) -> dict:
        command = "termux-wake-lock" if enabled else "termux-wake-unlock"
        await self._run(command, expect_json=False)
        return {"enabled": enabled}

    # --- clip ---
    async def get_clipboard(self) -> dict:
        result = await self._run("termux-clipboard-get", expect_json=False)
        assert isinstance(result, str)
        return {"text": result}

    async def set_clipboard(self, text: str) -> dict:
        await self._run("termux-clipboard-set", *text.split())
        return {}

    # --- volume ---
    async def get_volume(self) -> dict:
        data = await self._run("termux-volume", expect_json=True)
        # data is a list of {"stream": ..., "volume": ..., "max_volume": ...}
        streams = []
        for entry in data:
            stream = entry.get("stream", "?").lower()
            vol = entry.get("volume", 0)
            stream_data = {"stream": stream, "volume": vol}
            if entry.get("max_volume") is not None:
                stream_data["max_volume"] = entry["max_volume"]
            streams.append(stream_data)
        return {"streams": streams}

    async def set_volume(self, stream: str, level: int) -> dict:
        await self._run("termux-volume", stream, str(level))
        return {"stream": stream, "level": level}

    # --- brightness ---
    async def set_brightness(self, level: int) -> dict:
        await self._run("termux-brightness", str(level))
        return {"level": level}

    # --- vibrate ---
    async def vibrate(self, seconds: int = 1) -> dict:
        await self._run("termux-vibrate", "-d", str(seconds * 1000))
        return {"seconds": seconds}

    # --- toast ---
    async def toast(self, text: str) -> dict:
        await self._run("termux-toast", *text.split())
        return {}

    # --- notify ---
    async def notify(self, text: str) -> dict:
        await self._run("termux-notification", "--content", text)
        return {}

    # --- say (slow) ---
    async def speak(self, text: str) -> dict:
        await self._run("termux-tts-speak", *text.split(), timeout=_SLOW_TIMEOUTS["termux-tts-speak"])
        return {}

    # --- wifi ---
    async def get_wifi(self) -> dict:
        data = await self._run("termux-wifi-connectioninfo")
        assert isinstance(data, dict)
        return {
            "ssid": data.get("ssid", "unknown"),
            "rssi": data.get("rssi", "unknown"),
            "frequency_mhz": data.get("frequency_mhz", "unknown"),
        }

    async def set_wifi(self, enabled: bool) -> dict:
        # termux-wifi-enable prints nothing; plain output is expected.
        await self._run(
            "termux-wifi-enable",
            "true" if enabled else "false",
            expect_json=False,
        )
        return {"enabled": enabled}

    # --- camera info ---
    async def get_camera_info(self) -> dict:
        data = await self._run("termux-camera-info")
        cameras: list[dict[str, Any]] = []
        if isinstance(data, list):
            for entry in data:
                if not isinstance(entry, dict):
                    continue
                largest_width: int | None = None
                largest_height: int | None = None
                largest_area = -1
                sizes = entry.get("jpeg_output_sizes")
                if isinstance(sizes, list):
                    for size in sizes:
                        if not isinstance(size, dict):
                            continue
                        try:
                            width = int(size.get("width"))
                            height = int(size.get("height"))
                        except (TypeError, ValueError):
                            continue
                        area = width * height
                        if width > 0 and height > 0 and area > largest_area:
                            largest_area = area
                            largest_width = width
                            largest_height = height
                cameras.append(
                    {
                        "id": str(entry.get("id", "?")),
                        "facing": str(entry.get("facing", "unknown")),
                        "width": largest_width,
                        "height": largest_height,
                    }
                )
        return {"cameras": cameras}

    # --- audio info ---
    async def get_audio_info(self) -> dict:
        data = await self._run("termux-audio-info")
        if isinstance(data, dict):
            return dict(data)
        return {}

    # --- wifi scan ---
    async def scan_wifi(self) -> dict:
        data = await self._run("termux-wifi-scaninfo")
        networks: list[dict[str, Any]] = []
        if isinstance(data, list):
            for entry in data:
                if not isinstance(entry, dict):
                    continue
                raw_ssid = entry.get("ssid")
                ssid = str(raw_ssid).strip() if raw_ssid is not None else ""
                if not ssid or ssid.lower() == "<unknown ssid>":
                    ssid = "(hidden)"
                rssi = entry.get("rssi")
                try:
                    signal: int | None = int(rssi)
                except (TypeError, ValueError):
                    signal = None
                capabilities = str(
                    entry.get("capabilities", "") or ""
                ).upper()
                secured = any(
                    marker in capabilities
                    for marker in (
                        "WPA",
                        "WEP",
                        "SAE",
                        "PSK",
                        "EAP",
                        "OWE",
                    )
                )
                # BSSID is deliberately never read or returned.
                networks.append(
                    {
                        "ssid": ssid,
                        "signal": signal,
                        "secured": secured,
                    }
                )
        networks.sort(
            key=lambda item: (
                item["signal"] if item["signal"] is not None else -999
            ),
            reverse=True,
        )
        return {"networks": networks[:10]}

    # --- sensors ---
    @staticmethod
    def _sensor_names_from_list(data: Any) -> list[str]:
        sensors: list[str] = []
        if isinstance(data, dict):
            raw_sensors = data.get("sensors", [])
            if isinstance(raw_sensors, list):
                sensors = [str(item) for item in raw_sensors]
        elif isinstance(data, list):
            sensors = [str(item) for item in data]
        return sensors

    async def list_sensors(self) -> dict:
        data = await self._run("termux-sensor", "-l")
        return {"sensors": self._sensor_names_from_list(data)}

    @staticmethod
    def _raise_no_reading(sensor: str) -> None:
        raise PlatformError(
            f"No reading from {sensor} sensor.",
            code="failed",
            details={"kind": "sensor_no_reading", "sensor": sensor},
        )

    async def _cleanup_sensor(self) -> None:
        try:
            await self._run(
                "termux-sensor",
                "-c",
                timeout=_SENSOR_CLEANUP_TIMEOUT_SECONDS,
                expect_json=False,
            )
        except Exception:
            pass

    async def read_sensor(self, sensor: str) -> dict:
        if sensor not in _SENSOR_RULES:
            raise PlatformError(
                f"Unknown sensor: {sensor}",
                code="invalid_argument",
                details={"kind": "unknown_sensor", "sensor": sensor},
            )
        try:
            listed = await self._run(
                "termux-sensor",
                "-l",
                timeout=_SENSOR_READ_TIMEOUT_SECONDS,
            )
            names = self._sensor_names_from_list(listed)
            name = _pick_sensor_name(sensor, names)
            if name is None:
                raise PlatformError(
                    f"No matching {sensor} sensor found.",
                    code="not_found",
                    details={"kind": "sensor_not_found", "sensor": sensor},
                )
            raw = await self._run(
                "termux-sensor",
                "-s",
                name,
                "-n",
                "1",
                timeout=_SENSOR_READ_TIMEOUT_SECONDS,
                expect_json=False,
            )
        except MissingTermuxAPIError as exc:
            if getattr(exc, "code", None) == "timeout":
                await self._cleanup_sensor()
            raise

        text = raw.strip() if isinstance(raw, str) else ""
        if text == "No valid sensors were registered!":
            raise PlatformError(
                text,
                code="not_found",
                details={
                    "kind": "sensor_not_registered",
                    "sensor": sensor,
                    "sensor_name": name,
                },
            )
        if not text:
            self._raise_no_reading(sensor)
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            raise PlatformError(
                code="failed",
                details={
                    "kind": "invalid_json",
                    "command": "termux-sensor",
                    "text": text,
                },
            )
        if isinstance(payload, dict) and "error" in payload:
            error_text = str(payload["error"])
            raise PlatformError(
                code=self._error_code_for_detail(error_text),
                details={
                    "kind": "json_error",
                    "command": "termux-sensor",
                    "error": payload["error"],
                },
            )
        if not isinstance(payload, dict):
            self._raise_no_reading(sensor)
        entry = payload.get(name)
        values = entry.get("values") if isinstance(entry, dict) else None
        if not isinstance(values, list) or not values:
            self._raise_no_reading(sensor)
        numeric: list[float] = []
        for value in values:
            try:
                numeric.append(float(value))
            except (TypeError, ValueError):
                self._raise_no_reading(sensor)
        if sensor in ("accelerometer", "magnetometer") and len(numeric) < 3:
            self._raise_no_reading(sensor)
        return {"sensor": sensor, "name": name, "values": values}

    # --- network / telephony ---
    async def get_network_status(self) -> dict:
        data = await self._run("termux-telephony-deviceinfo")
        if not isinstance(data, dict):
            data = {}
        # Strict allowlist: identifiers (IMEI, ICCID, subscriber ID, etc.)
        # are dropped here and can never reach a Response or /debug.
        return {
            "network_operator_name": data.get("network_operator_name"),
            "network_type": data.get("network_type"),
            "network_roaming": data.get("network_roaming"),
            "data_enabled": data.get("data_enabled"),
            "sim_state": data.get("sim_state"),
        }

    # --- fingerprint (slow) ---
    async def fingerprint(self) -> dict:
        data = await self._run(
            "termux-fingerprint",
            timeout=_SLOW_TIMEOUTS["termux-fingerprint"],
            expect_json=True,
        )
        auth_result = (
            data.get("auth_result") if isinstance(data, dict) else None
        )
        if auth_result != "AUTH_RESULT_SUCCESS":
            raise PlatformError(
                "failed or cancelled",
                code="failed",
                details={
                    "kind": "fingerprint_failed",
                    "auth_result": auth_result,
                },
            )
        return {
            "errors": data.get("errors", []),
            "failed_attempts": data.get("failed_attempts", 0),
            "auth_result": auth_result,
        }

    # --- location (slow) ---
    async def get_location(self) -> dict:
        data = await self._run(
            "termux-location",
            "-p",
            "gps",
            "-r",
            "once",
            timeout=_SLOW_TIMEOUTS["termux-location"],
        )
        assert isinstance(data, dict)
        lat = data.get("latitude", "?")
        lon = data.get("longitude", "?")
        # Round altitude and accuracy to 1 decimal place.
        alt_value = data.get("altitude")
        acc_value = data.get("accuracy")
        alt = (
            round(float(alt_value), 1)
            if alt_value is not None and alt_value != "?"
            else "?"
        )
        acc = (
            round(float(acc_value), 1)
            if acc_value is not None and acc_value != "?"
            else "?"
        )
        return {
            "latitude": lat,
            "longitude": lon,
            "altitude": alt,
            "accuracy": acc,
        }

    # --- photo ---
    async def take_photo(self, camera: str) -> dict:
        os.makedirs(_MEDIA_ROOT, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        out_file = os.path.join(_MEDIA_ROOT, f"photo_{timestamp}.jpg")
        # Map camera name to ID: back -> 0, front -> 1
        cam_id = "0" if camera == "back" else "1"
        # Run with 30s timeout for slow camera operation
        await self._run("termux-camera-photo", "-c", cam_id, out_file, expect_json=False, timeout=30.0)
        # Verify file exists and isn't empty
        if not os.path.isfile(out_file) or os.path.getsize(out_file) == 0:
            raise PlatformError(
                code="failed",
                details={"kind": "photo_empty", "path": out_file},
            )
        return {"path": out_file}

    # --- record audio ---
    @property
    def is_recording(self) -> bool:
        """Whether record_audio("start") has an active recording."""
        return self._recording_file is not None

    async def stop_recording_on_exit(self) -> None:
        """Best-effort stop for app shutdown so the microphone is released."""
        if self._recording_file is None:
            return
        try:
            await self.record_audio("stop")
        except Exception:
            # Even if confirming the stop failed, still ask the recorder to quit.
            try:
                await self._run(
                    "termux-microphone-record", "-q", expect_json=False
                )
            except Exception:
                pass
        finally:
            self._recording_file = None

    async def record_audio(self, action: str) -> dict:
        """Start or stop recording and return structured recording data."""
        if action == "start":
            os.makedirs(_MEDIA_ROOT, exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            out_file = os.path.join(_MEDIA_ROOT, f"recording_{timestamp}.amr")
            # termux-microphone-record prints plain text, not JSON.
            # Record for max 5 minutes (300 seconds), amr_nb encoder,
            # 1 channel, 8000 Hz.
            await self._run(
                "termux-microphone-record",
                "-f",
                out_file,
                "-l",
                "300",
                "-e",
                "amr_nb",
                "-b",
                "12.2",
                "-r",
                "8000",
                "-c",
                "1",
                expect_json=False,
            )
            self._recording_file = out_file
            return {"status": "started", "path": out_file}

        if action == "stop":
            # Stop recording, then confirm the state with -i.
            await self._run("termux-microphone-record", "-q", expect_json=False)
            result = await self._run(
                "termux-microphone-record", "-i", expect_json=True
            )
            # _run already decoded JSON into a dict: {"isRecording": false}
            is_recording = (
                bool(result.get("isRecording", False))
                if isinstance(result, dict)
                else False
            )
            if is_recording:
                raise PlatformError(
                    code="failed",
                    details={"kind": "record_still_active"},
                )
            saved_file = self._recording_file
            self._recording_file = None
            return {"status": "stopped", "path": saved_file}

        raise PlatformError(
            code="invalid_argument",
            details={"kind": "invalid_record_action", "action": action},
        )

    # --- media pause/resume/stop ---
    async def media_pause_resume_stop(self, action: str) -> dict:
        # termux-media-player commands: pause, play, stop (resume is not a cmd, use play)
        # Output is plain text, not JSON
        if action == "resume":
            # resume uses the "play" command with no file argument
            text = await self._run("termux-media-player", "play", expect_json=False)
        else:
            text = await self._run("termux-media-player", action, expect_json=False)
        # Return the plain text output
        # e.g. "No track to pause", "Paused playback", "Stopped playback"
        output = text.strip() if text else ""
        return {"action": action, "output": output}

    # --- play media ---
    async def play_media(self, file_path: str, action: str) -> dict:
        # termux-media-player outputs plain text, not JSON.
        if action != "play":
            # pause, resume, stop - no file argument needed
            await self._run("termux-media-player", action, expect_json=False)
            return {"status": "ready"}

        clean_path = self._clean_path(file_path)

        # Check if the resolved path exists
        if not os.path.exists(clean_path):
            raise PlatformError(
                code="not_found",
                details={"kind": "file_not_found", "path": file_path},
            )

        await self._run("termux-media-player", "play", clean_path, expect_json=False)
        return {"status": "ready"}

    # --- speech to text (slow) ---
    async def speech_to_text(self) -> dict:
        # termux-speech-to-text runs and outputs text to stdout
        result = await self._run(
            "termux-speech-to-text", expect_json=False,
            timeout=_SLOW_TIMEOUTS["termux-speech-to-text"],
        )
        assert isinstance(result, str)
        return {"text": result.strip()}

    # --- share file ---
    async def share_file(self, file_path: str) -> dict:
        # termux-share takes the file as a positional argument, no -f flag
        clean_path = self._clean_path(file_path)
        await self._run("termux-share", clean_path, expect_json=False)
        return {}

    # --- open file ---
    async def open_file(self, file_path: str) -> dict:
        # termux-open may require "Allow external apps" permission
        clean_path = self._clean_path(file_path)
        await self._run("termux-open", clean_path, expect_json=False)
        return {"path": clean_path}

    # --- media scan ---
    async def scan_file(self, file_path: str) -> dict:
        clean_path = self._clean_path(file_path)
        if not os.path.exists(clean_path):
            raise PlatformError(
                code="not_found",
                details={"kind": "file_not_found", "path": file_path},
            )
        text = await self._run(
            "termux-media-scan", clean_path, expect_json=False
        )
        output = text.strip() if isinstance(text, str) else ""
        return {"path": clean_path, "output": output}

    # --- pick file (storage get) ---
    async def pick_file(self, name: str | None = None) -> dict:
        if name is not None and ("/" in name or ".." in name):
            message = (
                f"Invalid pick name '{name}': "
                "must not contain '/' or '..'."
            )
            raise PlatformError(
                message,
                code="invalid_argument",
                details={"kind": "pick_invalid_name", "name": name},
            )

        os.makedirs(_MEDIA_ROOT, exist_ok=True)
        if name:
            dest = os.path.join(_MEDIA_ROOT, name)
            if os.path.exists(dest):
                raise PlatformError(
                    f"File already exists: {dest}",
                    code="invalid_argument",
                    details={"kind": "pick_exists", "path": dest},
                )
        else:
            timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            base = f"picked_{timestamp}"
            dest = os.path.join(_MEDIA_ROOT, base)
            suffix = 1
            while os.path.exists(dest):
                dest = os.path.join(_MEDIA_ROOT, f"{base}_{suffix}")
                suffix += 1

        try:
            await self._run(
                "termux-storage-get",
                dest,
                expect_json=False,
                timeout=_PICK_TIMEOUT_SECONDS,
            )
        except MissingTermuxAPIError as exc:
            if getattr(exc, "code", None) == "timeout":
                raise PlatformError(
                    "No file picked.",
                    code="failed",
                    details={"kind": "pick_timeout", "path": dest},
                ) from exc
            raise

        elapsed = 0.0
        last_size: int | None = None
        stable_since: float | None = None
        while elapsed <= _PICK_TIMEOUT_SECONDS:
            size = 0
            try:
                if os.path.exists(dest):
                    size = os.path.getsize(dest)
            except OSError:
                size = 0
            if size > 0:
                if last_size is None or size != last_size:
                    last_size = size
                    stable_since = elapsed
                elif (
                    stable_since is not None
                    and elapsed - stable_since >= _PICK_STABLE_SECONDS
                ):
                    return {"path": dest}
            else:
                last_size = None
                stable_since = None
            if elapsed >= _PICK_TIMEOUT_SECONDS:
                break
            await asyncio.sleep(_PICK_POLL_INTERVAL)
            elapsed += _PICK_POLL_INTERVAL

        raise PlatformError(
            "No file picked.",
            code="failed",
            details={"kind": "pick_timeout", "path": dest},
        )

    # --- contacts ---
    async def list_contacts(self) -> dict:
        """Read contacts from termux-contact-list (never logged or saved)."""
        data = await self._run("termux-contact-list")
        contacts: list[dict[str, str]] = []
        if isinstance(data, list):
            for entry in data:
                if not isinstance(entry, dict):
                    continue
                name = entry.get("name")
                number = entry.get("number")
                if name is None and number is None:
                    continue
                contacts.append(
                    {
                        "name": "" if name is None else str(name),
                        "number": "" if number is None else str(number),
                    }
                )
        return {"contacts": contacts}

    async def find_contacts(self, name: str) -> dict:
        """Filter contacts case-insensitively by name substring (max 10)."""
        data = await self.list_contacts()
        query = name.casefold()
        matches = [
            contact
            for contact in data["contacts"]
            if query in contact["name"].casefold()
        ]
        return {"contacts": matches[:10]}

    async def call_number(self, number: str) -> dict:
        """Dial a number with termux-telephony-call (prints nothing on OK)."""
        try:
            clean_number = normalize_phone_number(number)
        except PhoneNumberError as exc:
            raise PlatformError(str(exc), code="invalid_argument") from exc
        await self._run(
            "termux-telephony-call",
            clean_number,
            expect_json=False,
        )
        return {}

    async def send_sms(self, number: str, message: str) -> dict:
        """Hand an SMS to the phone via termux-sms-send (stdin message)."""
        try:
            clean_number = normalize_phone_number(number)
        except PhoneNumberError as exc:
            raise PlatformError(str(exc), code="invalid_argument") from exc
        try:
            await self._run(
                "termux-sms-send",
                "-n",
                clean_number,
                expect_json=False,
                stdin=message,
            )
        except MissingTermuxAPIError as exc:
            if getattr(exc, "code", None) == "timeout":
                details = getattr(exc, "details", None)
                if isinstance(details, dict):
                    details["command"] = "termux-sms-send"
            raise
        return {}

    # --- notifications ---
    async def list_notifications(self) -> dict:
        """List the phone's notifications (never logged or saved)."""
        data = await self._run(
            "termux-notification-list",
            timeout=_SLOW_TIMEOUTS["termux-notification-list"],
        )
        notifications: list[dict[str, Any]] = []
        if isinstance(data, list):
            for entry in data:
                if not isinstance(entry, dict):
                    continue
                raw_title = entry.get("title")
                raw_content = entry.get("content")
                title = "" if raw_title is None else str(raw_title)
                content = "" if raw_content is None else str(raw_content)
                # Skip empty entries: no title and no content.
                if not title and not content:
                    continue
                package = entry.get("packageName")
                app = (
                    self._readable_app_name(str(package))
                    if package is not None
                    else "Unknown"
                )
                # "1970-01-01..." means no time was set; same as missing/empty.
                when = entry.get("when")
                if (
                    when is None
                    or str(when) == ""
                    or str(when).startswith("1970-01-01")
                ):
                    when = None
                notifications.append(
                    {
                        "app": app,
                        "title": title,
                        "content": content,
                        "when": when,
                    }
                )
        return {"notifications": notifications}

    @staticmethod
    def _readable_app_name(package_name: str) -> str:
        """Return a readable app name for a package name when possible."""
        name = _COMMON_APPS.get(package_name)
        if name is not None:
            return name
        # Fallback: use the last meaningful part of the package name, with
        # only the first letter capitalised. Skip generic trailing parts such
        # as "android" or "app" and use the part before. Never return empty.
        generics = ("android", "app")
        parts = [part for part in package_name.split(".") if part]
        while parts and parts[-1].lower() in generics:
            parts.pop()
        if not parts:
            return "Unknown"
        last = parts[-1]
        return last[:1].upper() + last[1:]

    # --- dialog ---
    async def show_dialog(self, question: str) -> dict:
        # termux-dialog returns JSON: {"code": -1, "text": "user input"} or {"code": -2, "text": ""}
        # code -1 means OK (answered), anything else means cancelled
        result = await self._run(
            "termux-dialog",
            "-t",
            question,
            timeout=_SLOW_TIMEOUTS["termux-dialog"],
            expect_json=True,
        )
        if isinstance(result, dict) and "code" in result and "text" in result:
            if result["code"] == -1:
                text = result["text"].strip() if isinstance(result["text"], str) else ""
                return {"cancelled": False, "text": text}
            return {"cancelled": True, "text": ""}
        # Fallback: return raw text if not JSON
        if isinstance(result, str):
            return {"cancelled": False, "text": result.strip()}
        return {"cancelled": True, "text": ""}

    @staticmethod
    def _to_float(value: Any) -> float | None:
        try:
            return float(value)
        except (TypeError, ValueError):
            return None
