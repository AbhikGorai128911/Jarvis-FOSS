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

_TERMUX_API_TOOLS = ("termux-battery-status", "termux-torch")


class TermuxPlatform(Platform):
    """Platform backed by Termux:API binaries (termux-battery-status, termux-torch)."""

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

    async def _run(self, *args: str) -> dict[str, Any] | str:
        self._ensure_tools_available()

        proc = await asyncio.create_subprocess_exec(
            *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )

        try:
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(), timeout=TIMEOUT_SECONDS
            )
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            missing = " ".join(args)
            raise MissingTermuxAPIError(
                f"Termux:API command timed out after {TIMEOUT_SECONDS:.0f}s: {missing}\n"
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
        try:
            return json.loads(text) if text else {}
        except json.JSONDecodeError:
            raise PlatformError(
                f"Termux:API returned invalid JSON from {args[0]}: {text!r}"
            )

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

    @staticmethod
    def _to_float(value: Any) -> float | None:
        try:
            return float(value)
        except (TypeError, ValueError):
            return None
