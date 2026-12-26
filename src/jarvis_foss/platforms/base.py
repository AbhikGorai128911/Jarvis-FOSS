"""Platform interface for Jarvis-FOSS."""

from __future__ import annotations

from abc import ABC, abstractmethod

from jarvis_foss.core.models import BatteryInfo


class PlatformError(Exception):
    """Raised by a Platform when hardware/OS access fails."""


class MissingTermuxAPIError(PlatformError):
    """Raised when Termux:API tooling is unavailable on the device."""


class Platform(ABC):
    """Hardware/OS abstraction layer for Jarvis-FOSS."""

    @abstractmethod
    async def get_battery(self) -> BatteryInfo:
        """Read current battery state."""

    @abstractmethod
    async def set_torch(self, enabled: bool) -> None:
        """Turn the device flashlight on/off."""

    @abstractmethod
    async def get_clipboard(self) -> str:
        """Read the system clipboard text."""

    @abstractmethod
    async def set_clipboard(self, text: str) -> None:
        """Set the system clipboard text."""

    @abstractmethod
    async def get_volume(self) -> str:
        """Return a formatted summary of audio stream volumes."""

    @abstractmethod
    async def set_volume(self, stream: str, level: int) -> None:
        """Set the volume level for the given audio stream."""

    @abstractmethod
    async def set_brightness(self, level: int) -> None:
        """Set screen brightness (0-255)."""

    @abstractmethod
    async def vibrate(self, seconds: int = 1) -> None:
        """Vibrate the device for the given seconds (1-10)."""

    @abstractmethod
    async def toast(self, text: str) -> None:
        """Display a toast message."""

    @abstractmethod
    async def notify(self, text: str) -> None:
        """Display a system notification."""

    @abstractmethod
    async def speak(self, text: str) -> None:
        """Speak text aloud using TTS."""

    @abstractmethod
    async def get_wifi(self) -> str:
        """Return a formatted summary of current Wi-Fi connection info."""

    @abstractmethod
    async def get_location(self) -> str:
        """Return a formatted summary of the device location."""
