"""Termux platform implementation backed by Termux:API.

Subprocesses are killed on timeout. Clear, user-facing errors mention both
the ``termux-api`` Python package and the Termux:API Android app.
"""

from __future__ import annotations

import asyncio
import json
import shutil
import os
from datetime import datetime
from typing import Any

from jarvis_foss.core.models import BatteryInfo
from jarvis_foss.platforms.base import (
    MissingTermuxAPIError,
    Platform,
    PlatformError,
)

TIMEOUT_SECONDS = 10.0
#: Base directory for Jarvis media (outside the repo).
_MEDIA_ROOT = os.path.expanduser("~/jarvis-media")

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
    "termux-tts-speak",
    "termux-wifi-connectioninfo",
    "termux-wifi-scaninfo",
    "termux-location",
    "termux-camera-photo",
    "termux-camera-info",
    "termux-audio-info",
    "termux-sensor",
    "termux-telephony-deviceinfo",
    "termux-microphone-record",
    "termux-speech-to-text",
    "termux-share",
    "termux-open",
    "termux-dialog",
    "termux-media-player",
)

# Slow commands need longer timeouts so they don't freeze the UI.
_SLOW_TIMEOUTS = {
    "termux-location": 15.0,
    "termux-tts-speak": 10.0,
    "termux-speech-to-text": 30.0,
    "termux-dialog": 120.0,
}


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

    async def _run(
        self,
        *args: str,
        timeout: float = TIMEOUT_SECONDS,
        expect_json: bool = True,
    ) -> Any:
        self._ensure_tools_available()

        proc = await asyncio.create_subprocess_exec(
            *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )

        try:
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(), timeout=timeout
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
    async def list_sensors(self) -> dict:
        data = await self._run("termux-sensor", "-l")
        sensors: list[str] = []
        if isinstance(data, dict):
            raw_sensors = data.get("sensors", [])
            if isinstance(raw_sensors, list):
                sensors = [str(item) for item in raw_sensors]
        elif isinstance(data, list):
            sensors = [str(item) for item in data]
        return {"sensors": sensors}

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

        # If the path exists as-is, use it.
        # Otherwise, remove matching quotes around path parts (shell-style), then expand "~".
        # Keep apostrophes that are part of a name (e.g. Don't Stop.flac).
        expanded = os.path.expanduser(file_path)
        # Check if the path exists as-is
        if os.path.exists(expanded):
            clean_path = expanded
        else:
            # Remove matching quotes around path parts
            parts = expanded.split(os.sep)
            cleaned_parts = []
            for part in parts:
                if len(part) >= 2 and ((part[0] == part[-1] == '"') or (part[0] == part[-1] == "'")):
                    inner = part[1:-1]
                    cleaned_parts.append(inner)
                else:
                    cleaned_parts.append(part)
            clean_path = os.sep.join(cleaned_parts)
            clean_path = os.path.expanduser(clean_path)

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
        # If the path exists as-is, use it.
        # Otherwise, remove matching quotes around path parts (shell-style), then expand "~".
        # Keep apostrophes that are part of a name (e.g. Don't Stop.flac).
        expanded = os.path.expanduser(file_path)
        # Check if the path exists as-is
        if os.path.exists(expanded):
            clean_path = expanded
        else:
            # Remove matching quotes around path parts
            # Shell-style: remove outermost matching quotes from each path component
            parts = expanded.split(os.sep)
            cleaned_parts = []
            for part in parts:
                # Check for matching single or double quotes at the start and end
                if len(part) >= 2 and ((part[0] == part[-1] == '"') or (part[0] == part[-1] == "'")):
                    # Keep apostrophes that are part of the name (e.g. Don't -> first char is ', last is ')
                    # But if the whole part is just a quoted name, strip the outer quotes
                    inner = part[1:-1]
                    # Only strip if there are no other unescaped quotes inside that would be apostrophes
                    # Simple heuristic: if removing quotes leaves a reasonable path, do it
                    cleaned_parts.append(inner)
                else:
                    cleaned_parts.append(part)
            clean_path = os.sep.join(cleaned_parts)
            # Expand ~ again after quote removal
            clean_path = os.path.expanduser(clean_path)
        await self._run("termux-share", clean_path, expect_json=False)
        return {}

    # --- open file ---
    async def open_file(self, file_path: str) -> dict:
        # termux-open may require "Allow external apps" permission
        # If the path exists as-is, use it.
        # Otherwise, remove matching quotes around path parts (shell-style), then expand "~".
        # Keep apostrophes that are part of a name (e.g. Don't Stop.flac).
        expanded = os.path.expanduser(file_path)
        # Check if the path exists as-is
        if os.path.exists(expanded):
            clean_path = expanded
        else:
            # Remove matching quotes around path parts
            parts = expanded.split(os.sep)
            cleaned_parts = []
            for part in parts:
                if len(part) >= 2 and ((part[0] == part[-1] == '"') or (part[0] == part[-1] == "'")):
                    inner = part[1:-1]
                    cleaned_parts.append(inner)
                else:
                    cleaned_parts.append(part)
            clean_path = os.sep.join(cleaned_parts)
            clean_path = os.path.expanduser(clean_path)
        await self._run("termux-open", clean_path, expect_json=False)
        return {"path": clean_path}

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
