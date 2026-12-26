"""Termux platform implementation backed by Termux:API.

Subprocesses are killed on timeout. Clear, user-facing errors mention both
the ``termux-api`` Python package and the Termux:API Android app.
"""

from __future__ import annotations

import asyncio
import json
import shutil
from typing import Any

from jarvis_foss.core.models import BatteryInfo
from jarvis_foss.platforms.base import (
    MissingTermuxAPIError,
    Platform,
    PlatformError,
)

TIMEOUT_SECONDS = 5.0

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
    "termux-location",
)

# Slow commands need longer timeouts so they don't freeze the UI.
_SLOW_TIMEOUTS = {
    "termux-location": 15.0,
    "termux-tts-speak": 10.0,
}


class TermuxPlatform(Platform):
    """Platform backed by Termux:API binaries."""

    def __init__(self) -> None:
        self._missing_tools = [
            tool for tool in _TERMUX_API_TOOLS if shutil.which(tool) is None
        ]

    def _ensure_tools_available(self) -> None:
        if self._missing_tools:
            raise MissingTermuxAPIError(
                "Termux:API tooling is not available on this device.\n"
                "Install both:\n"
                "  1. The Termux:API Android app (from F-Droid or GitHub), and\n"
                "  2. The termux-api package inside Termux: pkg install termux-api\n\n"
                f"Missing binaries: {', '.join(self._missing_tools)}"
            )

    async def _run(
        self,
        *args: str,
        timeout: float = TIMEOUT_SECONDS,
        expect_json: bool = True,
    ) -> dict[str, Any] | str:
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
                f"Termux:API command timed out after {timeout:.0f}s: {missing}\n"
                "Check BOTH:\n"
                "  1. The termux-api package is installed (pkg install termux-api), and\n"
                "  2. The Termux:API Android app is running/enabled.\n\n"
                "If this keeps happening, open Termux:API once and grant it permission."
            )

        if proc.returncode != 0:
            detail = stderr.decode(errors="replace").strip() or stdout.decode(
                errors="replace"
            ).strip()
            raise PlatformError(
                f"Termux:API command failed ({proc.returncode}): {args[0]}\n{detail}"
            )

        text = stdout.decode(errors="replace").strip()
        if expect_json:
            try:
                data = json.loads(text) if text else {}
            except json.JSONDecodeError:
                raise PlatformError(
                    f"Termux:API returned invalid JSON from {args[0]}: {text!r}"
                )
            if isinstance(data, dict) and "error" in data:
                raise PlatformError(
                    f"Termux:API error from {args[0]}: {data['error']}"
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

    async def set_torch(self, enabled: bool) -> None:
        await self._run("termux-torch", "on" if enabled else "off")

    # --- clip ---
    async def get_clipboard(self) -> str:
        result = await self._run("termux-clipboard-get", expect_json=False)
        assert isinstance(result, str)
        return result

    async def set_clipboard(self, text: str) -> None:
        await self._run("termux-clipboard-set", *text.split())

    # --- volume ---
    async def get_volume(self) -> str:
        result = await self._run("termux-volume", expect_json=False)
        assert isinstance(result, str)
        return result

    async def set_volume(self, stream: str, level: int) -> None:
        await self._run("termux-volume", stream, str(level))

    # --- brightness ---
    async def set_brightness(self, level: int) -> None:
        await self._run("termux-brightness", str(level))

    # --- vibrate ---
    async def vibrate(self, seconds: int = 1) -> None:
        await self._run("termux-vibrate", "-d", str(seconds * 1000))

    # --- toast ---
    async def toast(self, text: str) -> None:
        await self._run("termux-toast", *text.split())

    # --- notify ---
    async def notify(self, text: str) -> None:
        await self._run("termux-notification", "--content", text)

    # --- say (slow) ---
    async def speak(self, text: str) -> None:
        await self._run("termux-tts-speak", *text.split(), timeout=_SLOW_TIMEOUTS["termux-tts-speak"])

    # --- wifi ---
    async def get_wifi(self) -> str:
        data = await self._run("termux-wifi-connectioninfo")
        assert isinstance(data, dict)
        ssid = data.get("ssid", "unknown")
        rssi = data.get("rssi", "unknown")
        freq = data.get("frequency_mhz", "unknown")
        return f"Wi-Fi: {ssid}  signal {rssi} dBm  {freq} MHz"

    # --- location (slow) ---
    async def get_location(self) -> str:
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
        alt = data.get("altitude", "?")
        acc = data.get("accuracy", "?")
        return (
            f"Latitude: {lat}\n"
            f"Longitude: {lon}\n"
            f"Altitude: {alt} m\n"
            f"Accuracy: ±{acc} m"
        )

    @staticmethod
    def _to_float(value: Any) -> float | None:
        try:
            return float(value)
        except (TypeError, ValueError):
            return None
