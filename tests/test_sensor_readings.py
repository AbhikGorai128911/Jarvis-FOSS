"""Sensor reading commands from typed text to the real TermuxPlatform.

Only ``asyncio.create_subprocess_exec`` is mocked; parsing, routing and
``TermuxPlatform`` run unchanged.
"""

from __future__ import annotations

import asyncio
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from jarvis_foss.core.parser import ParseError, parse_command
from jarvis_foss.core.router import CommandRouter
from jarvis_foss.platforms.termux import (
    TermuxPlatform,
    _SENSOR_READ_TIMEOUT_SECONDS,
)
from jarvis_foss.tui.screens import HELP_TEXT

DATA_DIR = Path(__file__).parent / "data"
SENSOR_LIST = {
    "sensors": [
        "uncali_acc",
        "linear_acc",
        "bma5xy_acc",
        "uncali_mag",
        "qmc6308",
        "stk3a8x_als",
        "orientation",
    ]
}
SENSOR_VALUES = {
    "stk3a8x_als": [2],
    "orientation": [152],
    "bma5xy_acc": [1.234, -9.81, 0.5],
    "qmc6308": [3, 4, 12],
}
NEW_INTENTS = (
    "sensor.light",
    "sensor.compass",
    "sensor.accelerometer",
    "sensor.magnetometer",
)


class _FakeProc:
    def __init__(
        self,
        stdout: bytes = b"{}",
        stderr: bytes = b"",
        returncode: int = 0,
        timeout: bool = False,
    ) -> None:
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode
        self._timeout = timeout
        self.killed = False
        self.waited = False

    async def communicate(self):
        if self._timeout:
            raise asyncio.TimeoutError()
        return self.stdout, self.stderr

    async def wait(self):
        self.waited = True

    def kill(self):
        self.killed = True


def _real_platform() -> TermuxPlatform:
    platform = TermuxPlatform()
    platform._missing_tools = []
    return platform


class TestSensorReadings(unittest.IsolatedAsyncioTestCase):
    async def run_command(self, raw: str, stdout_for=None):
        platform = _real_platform()
        router = CommandRouter(platform)
        calls: list[list[str]] = []
        procs: list[_FakeProc] = []

        def fake_exec(*args, **kwargs):
            argv = [str(arg) for arg in args]
            calls.append(argv)
            if stdout_for is not None:
                result = stdout_for(argv)
                if isinstance(result, _FakeProc):
                    procs.append(result)
                    return result
                if result is not None:
                    proc = _FakeProc(stdout=result)
                    procs.append(proc)
                    return proc
            if argv == ["termux-sensor", "-l"]:
                proc = _FakeProc(stdout=json.dumps(SENSOR_LIST).encode())
            elif argv and argv[0] == "termux-sensor" and "-s" in argv:
                name = argv[argv.index("-s") + 1]
                proc = _FakeProc(
                    stdout=json.dumps(
                        {name: {"values": SENSOR_VALUES[name]}}
                    ).encode()
                )
            else:
                proc = _FakeProc()
            procs.append(proc)
            return proc

        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=fake_exec,
        ):
            response = await router.execute_raw(raw)
        return response, calls, procs

    async def test_required_light_phrases(self) -> None:
        argv = [
            ["termux-sensor", "-l"],
            ["termux-sensor", "-s", "stk3a8x_als", "-n", "1"],
        ]
        for phrase in ("light level", "light sensor", "how bright is it"):
            with self.subTest(phrase=phrase):
                request = parse_command(phrase)
                self.assertEqual(request.intent, "sensor.light")
                self.assertEqual(request.source["match"], "smart")
                response, calls, _ = await self.run_command(phrase)
                self.assertTrue(response.ok, response.message)
                self.assertEqual(response.intent, "sensor.light")
                self.assertEqual(response.message, "Light: 2 lux")
                self.assertEqual(calls, argv)

    async def test_compass_phrases_modulo_and_directions(self) -> None:
        argv = [
            ["termux-sensor", "-l"],
            ["termux-sensor", "-s", "orientation", "-n", "1"],
        ]
        for phrase in ("compass", "which direction am i facing"):
            with self.subTest(phrase=phrase):
                request = parse_command(phrase)
                self.assertEqual(request.intent, "sensor.compass")
                self.assertEqual(request.source["match"], "smart")
                response, calls, _ = await self.run_command(phrase)
                self.assertTrue(response.ok, response.message)
                self.assertEqual(response.message, "Heading: 152° (SE)")
                self.assertEqual(calls, argv)

        cases = (
            (0, "Heading: 0° (N)"),
            (45, "Heading: 45° (NE)"),
            (90, "Heading: 90° (E)"),
            (111.258209, "Heading: 111° (E)"),
            (135, "Heading: 135° (SE)"),
            (180, "Heading: 180° (S)"),
            (225, "Heading: 225° (SW)"),
            (270, "Heading: 270° (W)"),
            (315, "Heading: 315° (NW)"),
            (359.6, "Heading: 0° (N)"),
            (-10, "Heading: 350° (N)"),
            (512, "Heading: 152° (SE)"),
        )
        for value, expected in cases:
            with self.subTest(value=value):
                response, _calls, _ = await self.run_command(
                    "compass",
                    stdout_for=lambda argv, value=value: (
                        json.dumps({"orientation": {"values": [value, 0, 0]}}).encode()
                        if argv[:2] == ["termux-sensor", "-s"]
                        else None
                    ),
                )
                self.assertTrue(response.ok, response.message)
                self.assertEqual(response.message, expected)

    async def test_accelerometer_phrase_and_format(self) -> None:
        request = parse_command("accelerometer")
        self.assertEqual(request.intent, "sensor.accelerometer")
        self.assertEqual(request.source["match"], "smart")
        response, calls, _ = await self.run_command("accelerometer")
        self.assertTrue(response.ok, response.message)
        self.assertEqual(
            calls,
            [
                ["termux-sensor", "-l"],
                ["termux-sensor", "-s", "bma5xy_acc", "-n", "1"],
            ],
        )
        self.assertEqual(
            response.message,
            "x: 1.23 m/s²\ny: -9.81 m/s²\nz: 0.50 m/s²",
        )

    async def test_magnetometer_phrase_and_format(self) -> None:
        for phrase in ("magnetometer", "magnetic field"):
            with self.subTest(phrase=phrase):
                request = parse_command(phrase)
                self.assertEqual(request.intent, "sensor.magnetometer")
                self.assertEqual(request.source["match"], "smart")
                response, calls, _ = await self.run_command(phrase)
                self.assertTrue(response.ok, response.message)
                self.assertEqual(
                    calls,
                    [
                        ["termux-sensor", "-l"],
                        ["termux-sensor", "-s", "qmc6308", "-n", "1"],
                    ],
                )
                self.assertEqual(
                    response.message,
                    "x: 3.0 µT\ny: 4.0 µT\nz: 12.0 µT\ntotal: 13.0 µT",
                )

    async def test_sensor_list_stays_unchanged(self) -> None:
        request = parse_command("sensors")
        self.assertEqual(request.intent, "sensor.list")
        self.assertEqual(request.source["match"], "exact")
        response, calls, _ = await self.run_command("sensors")
        self.assertTrue(response.ok, response.message)
        self.assertEqual(calls, [["termux-sensor", "-l"]])
        self.assertIn("- stk3a8x_als", response.message)

    async def test_phrases_dataset_entries(self) -> None:
        entries = json.loads((DATA_DIR / "phrases.json").read_text())
        sensor_entries = [e for e in entries if e["intent"] in NEW_INTENTS]
        self.assertTrue(sensor_entries)
        texts = {entry["text"] for entry in sensor_entries}
        for required in (
            "light level",
            "light sensor",
            "how bright is it",
            "compass",
            "which direction am i facing",
            "accelerometer",
            "magnetometer",
            "magnetic field",
        ):
            self.assertIn(required, texts)

        for entry in sensor_entries:
            with self.subTest(text=entry["text"]):
                request = parse_command(entry["text"])
                self.assertEqual(request.intent, entry["intent"])
                self.assertEqual(request.source["match"], "smart")
                response, calls, _ = await self.run_command(entry["text"])
                self.assertTrue(response.ok, response.message)
                self.assertEqual(response.intent, entry["intent"])
                self.assertEqual(calls, entry["argv"])

    async def test_no_matching_sensor_is_not_found(self) -> None:
        response, calls, _ = await self.run_command(
            "light level",
            stdout_for=lambda argv: (
                json.dumps({"sensors": ["bma5xy_acc"]}).encode()
                if argv == ["termux-sensor", "-l"]
                else None
            ),
        )
        self.assertFalse(response.ok)
        self.assertEqual(response.intent, "sensor.light")
        self.assertEqual(response.error["code"], "not_found")
        self.assertEqual(calls, [["termux-sensor", "-l"]])

    async def test_unknown_sensor_plain_text_is_not_found(self) -> None:
        response, calls, _ = await self.run_command(
            "light level",
            stdout_for=lambda argv: (
                b"No valid sensors were registered!"
                if argv[:2] == ["termux-sensor", "-s"]
                else None
            ),
        )
        self.assertFalse(response.ok)
        self.assertEqual(response.error["code"], "not_found")
        self.assertEqual(
            calls,
            [
                ["termux-sensor", "-l"],
                ["termux-sensor", "-s", "stk3a8x_als", "-n", "1"],
            ],
        )

    async def test_no_data_and_missing_values_are_clear_no_reading(self) -> None:
        cases = (
            b"{}",
            b'{"stk3a8x_als": {}}',
            b'{"stk3a8x_als": {"values": []}}',
            b'{"stk3a8x_als": {"values": null}}',
        )
        expected_calls = [
            ["termux-sensor", "-l"],
            ["termux-sensor", "-s", "stk3a8x_als", "-n", "1"],
        ]
        for stdout in cases:
            with self.subTest(stdout=stdout):
                response, calls, _ = await self.run_command(
                    "light level",
                    stdout_for=lambda argv, stdout=stdout: (
                        stdout if argv[:2] == ["termux-sensor", "-s"] else None
                    ),
                )
                self.assertFalse(response.ok)
                self.assertEqual(response.error["code"], "failed")
                self.assertIn("no reading", response.message.lower())
                self.assertEqual(calls, expected_calls)

    async def test_accelerometer_missing_axis_is_no_reading(self) -> None:
        response, _calls, _ = await self.run_command(
            "accelerometer",
            stdout_for=lambda argv: (
                b'{"bma5xy_acc": {"values": [1, 2]}}'
                if argv[:2] == ["termux-sensor", "-s"]
                else None
            ),
        )
        self.assertFalse(response.ok)
        self.assertIn("no reading", response.message.lower())

    async def test_timeout_is_15s_and_runs_sensor_cleanup(self) -> None:
        self.assertEqual(_SENSOR_READ_TIMEOUT_SECONDS, 15.0)
        timed_out_proc = _FakeProc(timeout=True)
        calls: list[list[str]] = []

        def fake_exec(*args, **kwargs):
            argv = [str(arg) for arg in args]
            calls.append(argv)
            if argv == ["termux-sensor", "-l"]:
                return _FakeProc(stdout=json.dumps(SENSOR_LIST).encode())
            if argv[:2] == ["termux-sensor", "-s"]:
                return timed_out_proc
            if argv == ["termux-sensor", "-c"]:
                return _FakeProc(stdout=b"")
            return _FakeProc()

        platform = _real_platform()
        router = CommandRouter(platform)
        with patch(
            "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
            side_effect=fake_exec,
        ):
            response = await router.execute_raw("light level")

        self.assertFalse(response.ok)
        self.assertEqual(response.error["code"], "timeout")
        self.assertIn("timed out after 15s", response.message)
        self.assertTrue(timed_out_proc.killed)
        self.assertTrue(timed_out_proc.waited)
        self.assertEqual(
            calls,
            [
                ["termux-sensor", "-l"],
                ["termux-sensor", "-s", "stk3a8x_als", "-n", "1"],
                ["termux-sensor", "-c"],
            ],
        )

    async def test_torch_and_brightness_behave_exactly_as_before(self) -> None:
        response, calls, _ = await self.run_command("turn on the light")
        self.assertTrue(response.ok, response.message)
        self.assertEqual(response.intent, "torch.set")
        self.assertEqual(response.message, "Torch turned ON.")
        self.assertEqual(calls, [["termux-torch", "on"]])

        response, calls, _ = await self.run_command("switch off the light")
        self.assertTrue(response.ok, response.message)
        self.assertEqual(response.intent, "torch.set")
        self.assertEqual(response.message, "Torch turned OFF.")
        self.assertEqual(calls, [["termux-torch", "off"]])

        response, calls, _ = await self.run_command("brightness 128")
        self.assertTrue(response.ok, response.message)
        self.assertEqual(response.intent, "brightness.set")
        self.assertEqual(response.message, "Brightness set to 128.")
        self.assertEqual(calls, [["termux-brightness", "128"]])

        with self.assertRaises(ParseError) as ctx:
            parse_command("light")
        self.assertEqual(ctx.exception.code, "unknown_request")

    async def test_must_not_entries_include_torch_and_new_sensor_negations(self) -> None:
        entries = json.loads((DATA_DIR / "must_not.json").read_text())
        by_text = {entry["text"]: entry["reason"] for entry in entries}
        required = (
            "light",
            "don't turn on the light",
            "never turn off the light",
            "do not check the light level",
            "don't read the light sensor",
            "never show how bright it is",
            "proximity",
            "proximity sensor",
            "don't use the compass",
            "do not show which direction am i facing",
            "never check accelerometer",
            "don't read the magnetometer",
            "do not check magnetic field",
            "is the light on?",
            "turn on the light bulb",
            "turn on the light level",
        )
        for text in required:
            self.assertIn(text, by_text)
            with self.subTest(text=text):
                with self.assertRaises(ParseError):
                    parse_command(text)

                platform = _real_platform()
                router = CommandRouter(platform)
                calls: list[list[str]] = []

                def fail_exec(*args, **kwargs):
                    calls.append([str(arg) for arg in args])
                    raise AssertionError("must not execute a command")

                with patch(
                    "jarvis_foss.platforms.termux.asyncio.create_subprocess_exec",
                    side_effect=fail_exec,
                ):
                    response = await router.execute_raw(text)
                self.assertFalse(response.ok)
                self.assertEqual(calls, [])
                if by_text[text] == "negation":
                    self.assertEqual(response.message, "Okay, doing nothing.")

    def test_help_lists_readings_and_fits_40_columns(self) -> None:
        for needle in (
            "sensors",
            "light level",
            "compass",
            "accelerometer",
            "magnetometer",
            "turn on the torch",
            "set volume to 8",
        ):
            self.assertIn(needle, HELP_TEXT)
        for line in HELP_TEXT.splitlines():
            self.assertLessEqual(len(line), 40, repr(line))


if __name__ == "__main__":
    unittest.main()
