"""Platform interface for Jarvis-FOSS."""

from __future__ import annotations

from abc import ABC, abstractmethod

from jarvis_foss.core.models import BatteryInfo


class PlatformError(Exception):
    """Raised by a Platform when hardware/OS access fails."""

    def __init__(
        self,
        message: str | None = None,
        *,
        code: str = "failed",
        details: dict | None = None,
        hint: str | None = None,
    ) -> None:
        self.raw_message = message
        self.code = code
        self.details = details or {}
        self.hint = hint
        super().__init__(message or "")

    def __str__(self) -> str:
        from jarvis_foss.core.responder import format_platform_error

        return format_platform_error(self)


class MissingTermuxAPIError(PlatformError):
    """Raised when Termux:API tooling is unavailable on the device."""


class Platform(ABC):
    """Hardware/OS abstraction layer for Jarvis-FOSS."""

    @abstractmethod
    async def get_battery(self) -> BatteryInfo:
        """Read current battery state."""

    @abstractmethod
    async def set_torch(self, enabled: bool) -> dict:
        """Turn the device flashlight on/off."""

    @abstractmethod
    async def get_clipboard(self) -> dict:
        """Read the system clipboard text."""

    @abstractmethod
    async def set_clipboard(self, text: str) -> dict:
        """Set the system clipboard text."""

    @abstractmethod
    async def get_volume(self) -> dict:
        """Return structured audio stream volume data."""

    @abstractmethod
    async def set_volume(self, stream: str, level: int) -> dict:
        """Set the volume level for the given audio stream."""

    @abstractmethod
    async def set_brightness(self, level: int) -> dict:
        """Set screen brightness (0-255)."""

    @abstractmethod
    async def vibrate(self, seconds: int = 1) -> dict:
        """Vibrate the device for the given seconds (1-10)."""

    @abstractmethod
    async def toast(self, text: str) -> dict:
        """Display a toast message."""

    @abstractmethod
    async def notify(self, text: str) -> dict:
        """Display a system notification."""

    @abstractmethod
    async def speak(self, text: str) -> dict:
        """Speak text aloud using TTS."""

    @abstractmethod
    async def get_wifi(self) -> dict:
        """Return structured current Wi-Fi connection info."""

    @abstractmethod
    async def get_location(self) -> dict:
        """Return structured device location data."""

    @abstractmethod
    async def get_camera_info(self) -> dict:
        """Return available cameras and their largest JPEG sizes."""

    @abstractmethod
    async def get_audio_info(self) -> dict:
        """Return audio output configuration info."""

    @abstractmethod
    async def scan_wifi(self) -> dict:
        """Return nearby Wi-Fi networks, strongest first (no BSSID)."""

    @abstractmethod
    async def list_sensors(self) -> dict:
        """Return the list of device sensors."""

    @abstractmethod
    async def read_sensor(self, sensor: str) -> dict:
        """Read one sensor category (light, compass, accel, mag)."""

    @abstractmethod
    async def get_network_status(self) -> dict:
        """Return allowlisted mobile network status fields only."""

    @abstractmethod
    async def set_wake_lock(self, enabled: bool) -> dict:
        """Enable or disable the wake lock."""

    @abstractmethod
    async def set_wifi(self, enabled: bool) -> dict:
        """Turn Wi-Fi on or off."""

    @abstractmethod
    async def fingerprint(self) -> dict:
        """Authenticate with the fingerprint sensor."""

    @abstractmethod
    async def scan_file(self, file_path: str) -> dict:
        """Ask the media scanner to scan a file."""

    @abstractmethod
    async def pick_file(self, name: str | None = None) -> dict:
        """Let the user pick a file and save it in the media folder."""

    @abstractmethod
    async def list_contacts(self) -> dict:
        """Return contacts with names and numbers (never logged/saved)."""

    @abstractmethod
    async def find_contacts(self, name: str) -> dict:
        """Return contacts whose name contains ``name`` (max 10)."""

    @abstractmethod
    async def call_number(self, number: str) -> dict:
        """Place a phone call to ``number`` (cleaned to digits with +)."""

    @abstractmethod
    async def send_sms(self, number: str, message: str) -> dict:
        """Hand an SMS to the phone (cleaned number; message via stdin)."""

    @abstractmethod
    async def list_notifications(self) -> dict:
        """Return the phone's notifications (never logged/saved)."""
