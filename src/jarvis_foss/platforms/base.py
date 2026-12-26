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
