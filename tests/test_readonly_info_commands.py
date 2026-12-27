"""Tests for the read-only info commands from typed text to TermuxPlatform.

Only ``asyncio.create_subprocess_exec`` is mocked; parsing, routing and the
real ``TermuxPlatform`` run unchanged.
"""

from __future__ import annotations

import json
import unittest
from unittest.mock import patch

from jarvis_foss.core.parser import ParseError, parse_command
from jarvis_foss.core.router import CommandRouter
from jarvis_foss.platforms.termux import TermuxPlatform
from jarvis_foss.tui.screens import HELP_TEXT

NEW_COMMANDS = {
    "camera info": ("camera.info", ["termux-camera-info"]),
    "audio info": ("audio.info", ["termux-audio-info"]),
    "wifi scan": ("wifi.scan", ["termux-wifi-scaninfo"]),
    "sensors": ("sensor.list", ["termux-sensor", "-l"]),
    "network": ("network.status", ["termux-telephony-deviceinfo"]),
}


class _FakeProc:
    def __init__(
        self,
        stdout: bytes = b"{}",
        stderr: bytes = b"",
        returncode: int = 0,
    ) -> None:
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode

    async def communicate(self):
        return self.stdout, self.stderr

    async def wait(self):
        return None

    def kill(self):
        return None


def _real_platform() -> TermuxPlatform:
    platform = TermuxPlatform()
    platform._missing_tools = []
    return platform


class TestReadonlyInfoCommands(unittest.IsolatedAsyncioTestCase):
    async def run_command(self, raw: str, stdout: bytes):
        platform = _real_platform()
        router = CommandRouter(platform)
        calls: list[list[str]] = []

        def fake_exec(*args, **kwargs):
            calls.append([str(arg) for arg in args])
            return _FakeProc(stdout=stdout)

        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=fake_exec,
        ):
            response = await router.execute_raw(raw)
        return response, calls

    async def test_camera_info_nested_jpeg_sizes(self) -> None:
        payload = [
            {
                "id": 0,
                "facing": "back",
                "jpeg_output_sizes": [
                    {"width": 640, "height": 480},
                    {"width": 4000, "height": 3000},
                    {"width": 1920, "height": 1080},
                ],
            },
            {
                "id": 1,
                "facing": "front",
                "jpeg_output_sizes": [
                    {"width": 1280, "height": 720},
                ],
            },
        ]
        response, calls = await self.run_command(
            "camera info", json.dumps(payload).encode()
        )
        self.assertTrue(response.ok, response.message)
        self.assertEqual(response.intent, "camera.info")
        self.assertEqual(calls, [["termux-camera-info"]])
        self.assertEqual(
            response.data,
            {
                "cameras": [
                    {
                        "id": "0",
                        "facing": "back",
                        "width": 4000,
                        "height": 3000,
                    },
                    {
                        "id": "1",
                        "facing": "front",
                        "width": 1280,
                        "height": 720,
                    },
                ]
            },
        )
        self.assertIn("Camera 0: back, 4000x3000", response.message)
        self.assertIn("Camera 1: front, 1280x720", response.message)

        for phrase in ("show camera details", "what is my camera info"):
            with self.subTest(phrase=phrase):
                smart_response, smart_calls = await self.run_command(
                    phrase, json.dumps(payload).encode()
                )
                self.assertTrue(smart_response.ok, smart_response.message)
                self.assertEqual(smart_response.intent, "camera.info")
                self.assertEqual(
                    parse_command(phrase).source["match"], "smart"
                )
                self.assertEqual(smart_calls, [["termux-camera-info"]])

    async def test_camera_info_empty(self) -> None:
        response, calls = await self.run_command("camera info", b"[]")
        self.assertTrue(response.ok, response.message)
        self.assertEqual(response.message, "No cameras found.")
        self.assertEqual(calls, [["termux-camera-info"]])

    async def test_audio_info(self) -> None:
        payload = {
            "PROPERTY_OUTPUT_SAMPLE_RATE": "48000",
            "PROPERTY_OUTPUT_FRAMES_PER_BUFFER": "256",
            "PROPERTY_OUTPUT_SUPPORTED_AUDIO_FORMATS": (
                "AUDIO_FORMAT_PCM_16_BIT,AUDIO_FORMAT_PCM_8_BIT"
            ),
            "BLUETOOTH_A2DP_IS_ON": False,
            "WIREDHEADSET_IS_CONNECTED": False,
            "AUDIOTRACK_SAMPLE_RATE": 48000,
            "AUDIOTRACK_BUFFER_SIZE_IN_FRAMES": 3844,
            "AUDIOTRACK_SAMPLE_RATE_LOW_LATENCY": 48000,
            "AUDIOTRACK_BUFFER_SIZE_IN_FRAMES_LOW_LATENCY": 384,
        }
        response, calls = await self.run_command(
            "audio info", json.dumps(payload).encode()
        )
        self.assertTrue(response.ok, response.message)
        self.assertEqual(response.intent, "audio.info")
        self.assertEqual(calls, [["termux-audio-info"]])
        self.assertEqual(response.data, payload)
        self.assertIn("Sample rate: 48000", response.message)
        self.assertIn("Track rate: 48000", response.message)
        self.assertIn("Track buffer: 3844", response.message)
        self.assertIn("Low-latency rate: 48000", response.message)
        self.assertIn("Low-latency buffer: 384", response.message)
        self.assertIn("Bluetooth A2DP: no", response.message)
        self.assertIn("Wired headset: no", response.message)

        smart_response, smart_calls = await self.run_command(
            "show sound info", json.dumps(payload).encode()
        )
        self.assertTrue(smart_response.ok, smart_response.message)
        self.assertEqual(smart_response.intent, "audio.info")
        self.assertEqual(parse_command("show sound info").source["match"], "smart")
        self.assertEqual(smart_calls, [["termux-audio-info"]])

    async def test_audio_info_empty(self) -> None:
        response, calls = await self.run_command("audio info", b"{}")
        self.assertTrue(response.ok, response.message)
        self.assertEqual(response.message, "No audio info.")
        self.assertEqual(calls, [["termux-audio-info"]])

    async def test_wifi_scan_strongest_ten_hidden_open_secured_no_bssid(self) -> None:
        entries = []
        for index in range(1, 13):
            ssid = f"FakeNet-{index:02d}"
            if index == 3:
                ssid = ""
            capabilities = "[ESS]" if index == 2 else "[WPA2-PSK-CCMP][ESS]"
            entries.append(
                {
                    "ssid": ssid,
                    "bssid": f"AA:BB:CC:DD:EE:{index:02X}",
                    "rssi": -40 - (index * 2),
                    "capabilities": capabilities,
                    "frequency": 2412,
                }
            )
        # Deliberately unsorted input so the platform must sort strongest first.
        entries = list(reversed(entries))
        response, calls = await self.run_command(
            "wifi scan", json.dumps(entries).encode()
        )
        self.assertTrue(response.ok, response.message)
        self.assertEqual(response.intent, "wifi.scan")
        self.assertEqual(calls, [["termux-wifi-scaninfo"]])

        networks = response.data["networks"]
        self.assertEqual(len(networks), 10)
        self.assertTrue(all(set(n) == {"ssid", "signal", "secured"} for n in networks))
        self.assertEqual(
            [n["signal"] for n in networks],
            [-42, -44, -46, -48, -50, -52, -54, -56, -58, -60],
        )
        self.assertEqual(networks[0]["ssid"], "FakeNet-01")
        self.assertEqual(networks[2]["ssid"], "(hidden)")
        self.assertFalse(networks[1]["secured"])
        self.assertTrue(networks[0]["secured"])
        self.assertNotIn("FakeNet-11", response.message)
        self.assertNotIn("FakeNet-12", response.message)
        self.assertIn("FakeNet-01\n  -42 dBm, secured", response.message)
        self.assertIn("FakeNet-02\n  -44 dBm, open", response.message)
        self.assertIn("(hidden)\n  -46 dBm, secured", response.message)
        self.assertNotIn("AA:BB:CC", response.message)
        self.assertNotIn("bssid", repr(response.data).lower())
        self.assertNotIn("AA:BB:CC", repr(response.data))

        smart_response, smart_calls = await self.run_command(
            "show nearby wifi networks", json.dumps(entries).encode()
        )
        self.assertTrue(smart_response.ok, smart_response.message)
        self.assertEqual(smart_response.intent, "wifi.scan")
        self.assertEqual(
            parse_command("show nearby wifi networks").source["match"], "smart"
        )
        self.assertEqual(smart_calls, [["termux-wifi-scaninfo"]])

    async def test_wifi_scan_long_names_not_truncated(self) -> None:
        open_name = "VeryLongOpenNetworkName-" + "x" * 30
        secured_name = "VeryLongSecuredNetworkName-" + "y" * 30
        entries = [
            {
                "ssid": open_name,
                "rssi": -70,
                "capabilities": "[ESS]",
            },
            {
                "ssid": secured_name,
                "rssi": -65,
                "capabilities": "[WPA2-PSK-CCMP][ESS]",
            },
        ]
        response, calls = await self.run_command(
            "wifi scan", json.dumps(entries).encode()
        )
        self.assertTrue(response.ok, response.message)
        self.assertEqual(calls, [["termux-wifi-scaninfo"]])
        self.assertEqual(
            response.message,
            f"{secured_name}\n"
            "  -65 dBm, secured\n"
            f"{open_name}\n"
            "  -70 dBm, open",
        )
        self.assertNotIn("...", response.message)
        self.assertIn(open_name, response.message)
        self.assertIn(secured_name, response.message)

    async def test_wifi_scan_empty(self) -> None:
        response, calls = await self.run_command("wifi scan", b"[]")
        self.assertTrue(response.ok, response.message)
        self.assertEqual(response.message, "No Wi-Fi networks found.")
        self.assertEqual(calls, [["termux-wifi-scaninfo"]])

    async def test_sensors(self) -> None:
        payload = {
            "sensors": ["Fake Accelerometer", "Fake Gyroscope", "gravity"]
        }
        response, calls = await self.run_command(
            "sensors", json.dumps(payload).encode()
        )
        self.assertTrue(response.ok, response.message)
        self.assertEqual(response.intent, "sensor.list")
        self.assertEqual(calls, [["termux-sensor", "-l"]])
        self.assertEqual(response.data, payload)
        self.assertIn("- Fake Accelerometer", response.message)
        self.assertIn("- Fake Gyroscope", response.message)
        self.assertIn("- gravity", response.message)

        for phrase in ("list sensors", "what sensors are available"):
            with self.subTest(phrase=phrase):
                smart_response, smart_calls = await self.run_command(
                    phrase, json.dumps(payload).encode()
                )
                self.assertTrue(smart_response.ok, smart_response.message)
                self.assertEqual(smart_response.intent, "sensor.list")
                self.assertEqual(parse_command(phrase).source["match"], "smart")
                self.assertEqual(smart_calls, [["termux-sensor", "-l"]])

    async def test_sensors_empty(self) -> None:
        for stdout in (b"[]", b'{"sensors": []}'):
            with self.subTest(stdout=stdout):
                response, calls = await self.run_command("sensors", stdout)
                self.assertTrue(response.ok, response.message)
                self.assertEqual(response.message, "No sensors found.")
                self.assertEqual(calls, [["termux-sensor", "-l"]])

    async def test_network_status_allowlist_and_string_data_enabled(self) -> None:
        payload = {
            "network_operator_name": "FakeCarrier",
            "network_type": "lte",
            "network_roaming": False,
            "data_enabled": "false",
            "sim_state": "ready",
            "device_id": "SECRET-DEVICE-ID",
            "imei": "SECRET-IMEI",
            "subscriber_id": "SECRET-SUBSCRIBER-ID",
            "sim_serial_number": "SECRET-SIM-SERIAL",
            "network_operator": "310260",
            "mcc": "310",
            "mnc": "260",
            "cell_id": "SECRET-CELL-ID",
        }
        response, calls = await self.run_command(
            "network", json.dumps(payload).encode()
        )
        self.assertTrue(response.ok, response.message)
        self.assertEqual(response.intent, "network.status")
        self.assertEqual(calls, [["termux-telephony-deviceinfo"]])
        self.assertEqual(
            response.data,
            {
                "network_operator_name": "FakeCarrier",
                "network_type": "lte",
                "network_roaming": False,
                "data_enabled": "false",
                "sim_state": "ready",
            },
        )
        self.assertIsInstance(response.data["data_enabled"], str)
        for secret in (
            "SECRET-DEVICE-ID",
            "SECRET-IMEI",
            "SECRET-SUBSCRIBER-ID",
            "SECRET-SIM-SERIAL",
            "SECRET-CELL-ID",
            "device_id",
            "imei",
            "subscriber_id",
            "sim_serial_number",
        ):
            self.assertNotIn(secret, repr(response.data))
            self.assertNotIn(secret, response.message)
        self.assertIn("Operator: FakeCarrier", response.message)
        self.assertIn("Network type: lte", response.message)
        self.assertIn("Roaming: no", response.message)
        self.assertIn("Data enabled: no", response.message)
        self.assertIn("SIM state: ready", response.message)

        for phrase in ("what is my network status", "show mobile network status"):
            with self.subTest(phrase=phrase):
                smart_response, smart_calls = await self.run_command(
                    phrase, json.dumps(payload).encode()
                )
                self.assertTrue(smart_response.ok, smart_response.message)
                self.assertEqual(smart_response.intent, "network.status")
                self.assertEqual(parse_command(phrase).source["match"], "smart")
                self.assertEqual(smart_calls, [["termux-telephony-deviceinfo"]])

    async def test_network_status_empty(self) -> None:
        for stdout in (b"{}", b"[]"):
            with self.subTest(stdout=stdout):
                response, calls = await self.run_command("network", stdout)
                self.assertTrue(response.ok, response.message)
                self.assertEqual(response.message, "No network info.")
                self.assertEqual(calls, [["termux-telephony-deviceinfo"]])

    async def test_json_error_dict_never_succeeds(self) -> None:
        for raw, (intent, argv) in NEW_COMMANDS.items():
            with self.subTest(raw=raw):
                response, calls = await self.run_command(
                    raw, b'{"error": "Fake permission denied"}'
                )
                self.assertFalse(response.ok)
                self.assertEqual(response.intent, intent)
                self.assertEqual(calls, [argv])
                self.assertEqual(
                    response.message,
                    f"Termux:API error from {argv[0]}: Fake permission denied",
                )

    async def test_usage_errors_run_nothing(self) -> None:
        cases = {
            "camera": "Usage: camera info",
            "camera side": "Usage: camera info",
            "camera info extra": "Usage: camera info",
            "audio": "Usage: audio info",
            "audio loud": "Usage: audio info",
            "wifi scan extra": "Usage: wifi scan",
            "sensors extra": "Usage: sensors",
            "network extra": "Usage: network",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                response, calls = await self.run_command(raw, b"{}")
                self.assertFalse(response.ok)
                self.assertEqual(response.message, expected)
                self.assertEqual(calls, [])

    async def test_negations_run_nothing(self) -> None:
        for raw in (
            "do not show cameras",
            "never scan wifi",
            "do not check audio info",
            "never list sensors",
            "do not show network status",
        ):
            with self.subTest(raw=raw):
                with self.assertRaises(ParseError):
                    parse_command(raw)
                response, calls = await self.run_command(raw, b"{}")
                self.assertFalse(response.ok)
                self.assertEqual(response.message, "Okay, doing nothing.")
                self.assertEqual(calls, [])

    async def test_help_lists_new_commands_within_40_columns(self) -> None:
        for command in NEW_COMMANDS:
            self.assertIn(command, HELP_TEXT)
        for line in HELP_TEXT.splitlines():
            self.assertLessEqual(len(line), 40, repr(line))


if __name__ == "__main__":
    unittest.main()
