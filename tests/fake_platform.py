"""In-memory FakePlatform implementing Platform for tests."""

from __future__ import annotations

from jarvis_foss.core.models import BatteryInfo
from jarvis_foss.platforms.base import Platform


class FakePlatform(Platform):
    """Platform double that records calls and returns canned battery state."""

    def __init__(
        self,
        battery: BatteryInfo | None = None,
        raise_on_battery: Exception | None = None,
        raise_on_torch: Exception | None = None,
        raise_on_clipboard: Exception | None = None,
        raise_on_volume: Exception | None = None,
        raise_on_brightness: Exception | None = None,
        raise_on_vibrate: Exception | None = None,
        raise_on_toast: Exception | None = None,
        raise_on_notify: Exception | None = None,
        raise_on_speak: Exception | None = None,
        raise_on_wifi: Exception | None = None,
        raise_on_location: Exception | None = None,
    ) -> None:
        self._battery = battery or BatteryInfo(percentage=50, status="CHARGING")
        self._raise_on_battery = raise_on_battery
        self._raise_on_torch = raise_on_torch
        self._raise_on_clipboard = raise_on_clipboard
        self._raise_on_volume = raise_on_volume
        self._raise_on_brightness = raise_on_brightness
        self._raise_on_vibrate = raise_on_vibrate
        self._raise_on_toast = raise_on_toast
        self._raise_on_notify = raise_on_notify
        self._raise_on_speak = raise_on_speak
        self._raise_on_wifi = raise_on_wifi
        self._raise_on_location = raise_on_location
        self.torch_calls: list[bool] = []
        self.battery_calls = 0
        self.clipboard_text: str = ""
        self.volume_set_calls: list[tuple[str, int]] = []
        self.brightness_set_calls: list[int] = []
        self.vibrate_calls = 0
        self.vibrate_seconds_calls: list[int] = []
        self.toast_texts: list[str] = []
        self.notify_texts: list[str] = []
        self.speak_texts: list[str] = []

    async def get_battery(self) -> BatteryInfo:
        self.battery_calls += 1
        if self._raise_on_battery is not None:
            raise self._raise_on_battery
        return self._battery

    async def set_torch(self, enabled: bool) -> None:
        self.torch_calls.append(enabled)
        if self._raise_on_torch is not None:
            raise self._raise_on_torch

    # --- clip ---
    async def get_clipboard(self) -> str:
        if self._raise_on_clipboard is not None:
            raise self._raise_on_clipboard
        return self.clipboard_text

    async def set_clipboard(self, text: str) -> None:
        if self._raise_on_clipboard is not None:
            raise self._raise_on_clipboard
        self.clipboard_text = text

    # --- volume ---
    async def get_volume(self) -> str:
        if self._raise_on_volume is not None:
            raise self._raise_on_volume
        return "Music: 7/15\nNotification: 5/15\nRing: 7/15"

    async def set_volume(self, stream: str, level: int) -> None:
        if self._raise_on_volume is not None:
            raise self._raise_on_volume
        self.volume_set_calls.append((stream, level))

    # --- brightness ---
    async def set_brightness(self, level: int) -> None:
        if self._raise_on_brightness is not None:
            raise self._raise_on_brightness
        self.brightness_set_calls.append(level)

    # --- vibrate ---
    async def vibrate(self, seconds: int = 1) -> None:
        if self._raise_on_vibrate is not None:
            raise self._raise_on_vibrate
        self.vibrate_calls += 1
        self.vibrate_seconds_calls.append(seconds)

    # --- toast ---
    async def toast(self, text: str) -> None:
        if self._raise_on_toast is not None:
            raise self._raise_on_toast
        self.toast_texts.append(text)

    # --- notify ---
    async def notify(self, text: str) -> None:
        if self._raise_on_notify is not None:
            raise self._raise_on_notify
        self.notify_texts.append(text)

    # --- say ---
    async def speak(self, text: str) -> None:
        if self._raise_on_speak is not None:
            raise self._raise_on_speak
        self.speak_texts.append(text)

    # --- wifi ---
    async def get_wifi(self) -> str:
        if self._raise_on_wifi is not None:
            raise self._raise_on_wifi
        return "SSID: MyNetwork\nSignal: -65 dBm\nFrequency: 2412 MHz"

    # --- location ---
    async def get_location(self) -> str:
        if self._raise_on_location is not None:
            raise self._raise_on_location
        return (
            "Latitude: -26.2041\n"
            "Longitude: 28.0473\n"
            "Altitude: -500.0 m\n"
            "Accuracy: ±10 m"
        )


__all__ = ["FakePlatform"]
