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
        raise_on_send_sms: Exception | None = None,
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
        self._raise_on_send_sms = raise_on_send_sms
        self.torch_calls: list[bool] = []
        self.wake_calls: list[bool] = []
        self.wifi_set_calls: list[bool] = []
        self.fingerprint_calls = 0
        self.scan_file_calls: list[str] = []
        self.pick_file_calls: list[str | None] = []
        self.battery_calls = 0
        self.clipboard_text: str = ""
        self.volume_set_calls: list[tuple[str, int]] = []
        self.brightness_set_calls: list[int] = []
        self.vibrate_calls = 0
        self.vibrate_seconds_calls: list[int] = []
        self.toast_texts: list[str] = []
        self.notify_texts: list[str] = []
        self.speak_texts: list[str] = []
        self.camera_info = {
            "cameras": [
                {
                    "id": "0",
                    "facing": "back",
                    "width": 3264,
                    "height": 2448,
                }
            ]
        }
        self.audio_info = {
            "PROPERTY_OUTPUT_SAMPLE_RATE": "48000",
            "BLUETOOTH_A2DP_IS_ON": True,
            "WIREDHEADSET_IS_CONNECTED": False,
        }
        self.wifi_scan = {
            "networks": [
                {"ssid": "FakeNet", "signal": -60, "secured": True}
            ]
        }
        self.sensors = {"sensors": ["Touch Sensor", "gravity"]}
        self.sensor_readings = {
            "light": {"sensor": "light", "name": "fake_als", "values": [2]},
            "compass": {
                "sensor": "compass",
                "name": "orientation",
                "values": [152],
            },
            "accelerometer": {
                "sensor": "accelerometer",
                "name": "fake_acc",
                "values": [0.0, 9.81, 0.0],
            },
            "magnetometer": {
                "sensor": "magnetometer",
                "name": "fake_mag",
                "values": [10.0, 20.0, 30.0],
            },
        }
        self.sensor_read_calls: list[str] = []
        self.network_status = {
            "network_operator_name": "FakeCarrier",
            "network_type": "lte",
            "network_roaming": False,
            "data_enabled": "false",
            "sim_state": "ready",
        }
        self.contacts = [
            {"name": "Fake Alice", "number": "555-0100"},
            {"name": "Fake Bob", "number": "555-0101"},
        ]
        self.contacts_calls = 0
        self.find_contacts_calls: list[str] = []
        self.call_calls: list[str] = []
        self.send_sms_calls: list[tuple[str, str]] = []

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

    async def set_wifi(self, enabled: bool) -> dict:
        if self._raise_on_wifi is not None:
            raise self._raise_on_wifi
        self.wifi_set_calls.append(enabled)
        return {"enabled": enabled}

    # --- wake lock ---
    async def set_wake_lock(self, enabled: bool) -> dict:
        self.wake_calls.append(enabled)
        return {"enabled": enabled}

    # --- fingerprint ---
    async def fingerprint(self) -> dict:
        self.fingerprint_calls += 1
        return {
            "errors": [],
            "failed_attempts": 0,
            "auth_result": "AUTH_RESULT_SUCCESS",
        }

    # --- media scan ---
    async def scan_file(self, file_path: str) -> dict:
        self.scan_file_calls.append(file_path)
        return {
            "path": file_path,
            "output": "Finished scanning 1 file(s)",
        }

    # --- file picker ---
    async def pick_file(self, name: str | None = None) -> dict:
        self.pick_file_calls.append(name)
        filename = name or "picked_20260101-000000"
        return {"path": f"/home/user/jarvis-media/{filename}"}

    # --- read-only info ---
    async def get_camera_info(self) -> dict:
        return self.camera_info

    async def get_audio_info(self) -> dict:
        return self.audio_info

    async def scan_wifi(self) -> dict:
        return self.wifi_scan

    async def list_sensors(self) -> dict:
        return self.sensors

    async def read_sensor(self, sensor: str) -> dict:
        self.sensor_read_calls.append(sensor)
        return self.sensor_readings[sensor]

    async def get_network_status(self) -> dict:
        return self.network_status

    # --- contacts ---
    async def list_contacts(self) -> dict:
        self.contacts_calls += 1
        return {"contacts": list(self.contacts)}

    async def find_contacts(self, name: str) -> dict:
        self.find_contacts_calls.append(name)
        self.contacts_calls += 1
        query = name.casefold()
        matches = [
            contact
            for contact in self.contacts
            if query in str(contact.get("name", "")).casefold()
        ]
        return {"contacts": matches[:10]}

    async def call_number(self, number: str) -> dict:
        self.call_calls.append(number)
        return {}

    async def send_sms(self, number: str, message: str) -> dict:
        if self._raise_on_send_sms is not None:
            raise self._raise_on_send_sms
        self.send_sms_calls.append((number, message))
        return {}

    # --- notifications ---
    async def list_notifications(self) -> dict:
        return {"notifications": []}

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
