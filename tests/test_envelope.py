"""Tests for JSON envelopes, registry, strict router and responder."""

import asyncio
import unittest

from jarvis_foss.core.envelope import (
    EnvelopeValidationError,
    Request,
    Response,
    next_request_id,
    reset_request_counter,
)
from jarvis_foss.core.parser import parse_command
from jarvis_foss.core.registry import INTENTS, REGISTRY
from jarvis_foss.core.responder import render_response
from jarvis_foss.core.router import CommandRouter
from tests.fake_platform import FakePlatform


class TestEnvelope(unittest.TestCase):
    def test_request_roundtrip_and_fields(self):
        reset_request_counter(0)
        self.assertEqual(next_request_id(), "r-0001")
        self.assertEqual(next_request_id(), "r-0002")
        req = Request(
            intent="brightness.set",
            args={"level": 128},
            source={"text": "brightness 128", "rule": "brightness.set",
                    "match": "exact"},
        )
        self.assertEqual(req.id, "r-0003")
        self.assertEqual(req.v, 1)
        self.assertEqual(req.type, "request")
        self.assertFalse(req.confirm)
        data = req.to_dict()
        self.assertEqual(
            set(data.keys()),
            {"v", "type", "id", "intent", "args", "source", "confirm"},
        )
        self.assertEqual(data["source"]["match"], "exact")
        self.assertEqual(Request.from_dict(data).to_dict(), data)

    def test_request_validation(self):
        base = {
            "v": 1,
            "type": "request",
            "id": "r-0009",
            "intent": "battery.get",
            "args": {},
            "source": {"text": "battery", "rule": "battery.get",
                       "match": "exact"},
            "confirm": False,
        }
        for key, value in (
            ("v", 2),
            ("type", "response"),
            ("id", "bad"),
            ("intent", "does.not.exist"),
            ("confirm", "no"),
        ):
            with self.subTest(key=key):
                bad = dict(base)
                bad[key] = value
                with self.assertRaises(EnvelopeValidationError):
                    Request.from_dict(bad)
        with self.assertRaises(EnvelopeValidationError):
            Request.from_dict({**base, "args": {"bogus": 1}})
        with self.assertRaises(EnvelopeValidationError):
            Request.from_dict({**base, "intent": "brightness.set", "args": {}})
        with self.assertRaises(EnvelopeValidationError):
            Request.from_dict(
                {**base, "intent": "brightness.set", "args": {"level": 300}}
            )
        with self.assertRaises(EnvelopeValidationError):
            Request.from_dict(
                {**base, "source": {"text": "battery",
                                    "rule": "battery.get", "match": "fuzzy"}}
            )

    def test_response_roundtrip(self):
        response = Response(
            id="r-0001",
            intent="torch.set",
            ok=True,
            data={"enabled": True},
            error=None,
        )
        data = response.to_dict()
        self.assertEqual(data["v"], 1)
        self.assertEqual(data["type"], "response")
        self.assertIsNone(data["error"])
        self.assertEqual(Response.from_dict(data).to_dict(), data)

        error_response = Response(
            id="r-0002",
            intent="torch.set",
            ok=False,
            data=None,
            error={"code": "missing_argument", "message": "x", "hint": None},
        )
        data = error_response.to_dict()
        self.assertEqual(data["error"]["code"], "missing_argument")
        self.assertEqual(Response.from_dict(data).to_dict(), data)

    def test_response_validation(self):
        with self.assertRaises(EnvelopeValidationError):
            Response(id="r-0001", intent="x", ok=True, error={
                "code": "failed", "message": "no", "hint": None})
        with self.assertRaises(EnvelopeValidationError):
            Response(id="r-0001", intent="x", ok=False, error={
                "code": "weird", "message": "x", "hint": None})
        with self.assertRaises(EnvelopeValidationError):
            Response(id="r-0001", intent="x", ok=False, error=None)


class TestRegistry(unittest.TestCase):
    def test_all_intents_present(self):
        expected = {
            "battery.get", "torch.set", "clipboard.get", "clipboard.set",
            "volume.get", "volume.set", "brightness.set", "vibrate",
            "toast.show", "notification.show", "speech.say",
            "speech.listen", "wifi.get", "wifi.scan", "camera.info",
            "audio.info", "sensor.list", "network.status",
            "location.get", "photo.take",
            "record.start", "record.stop", "media.play", "media.pause",
            "media.resume", "media.stop", "file.share", "file.open",
            "dialog.ask", "wake.set", "wifi.set", "fingerprint.auth",
            "file.scan", "file.pick", "contacts.list", "contacts.find",
            "call.request", "sms.request", "message.request",
            "whatsapp.request",
            "notifications.list", "sensor.light", "sensor.compass",
            "sensor.accelerometer", "sensor.magnetometer",
        }
        self.assertEqual(set(REGISTRY.keys()), expected)
        self.assertIs(INTENTS, REGISTRY)
        for spec in REGISTRY.values():
            self.assertIsInstance(spec.needs_confirmation, bool)
            self.assertTrue(spec.help_text)
            self.assertIsInstance(spec.argument_names, tuple)


class TestStrictRouter(unittest.TestCase):
    def test_parse_produces_valid_request(self):
        req = parse_command("brightness 128")
        self.assertIsInstance(req, Request)
        req.validate()

    def test_router_rejects_non_request(self):
        router = CommandRouter(FakePlatform())
        result = asyncio.run(router.execute("battery"))  # type: ignore[arg-type]
        self.assertIsInstance(result, Response)
        self.assertFalse(result.ok)
        self.assertIn(result.error["code"], {
            "missing_argument", "invalid_argument", "unknown_request",
            "permission_missing", "tool_missing", "timeout", "not_found",
            "failed",
        })

    def test_parse_error_is_error_response(self):
        router = CommandRouter(FakePlatform())
        result = asyncio.run(router.execute_raw("bogus"))
        self.assertIsInstance(result, Response)
        self.assertFalse(result.ok)
        self.assertEqual(result.error["code"], "unknown_request")
        self.assertEqual(
            render_response(result),
            "Unknown command: 'bogus'. Type /help to see available commands.",
        )

    def test_response_message_uses_responder(self):
        response = Response(
            id="r-0001",
            intent="torch.set",
            ok=True,
            data={"enabled": True},
        )
        self.assertEqual(render_response(response), "Torch turned ON.")
        self.assertEqual(response.message, "Torch turned ON.")


class TestCoreBoundary(unittest.TestCase):
    def test_all_core_files_have_no_textual_or_termux_imports(self):
        import importlib
        import pathlib

        import jarvis_foss.core as core_pkg

        core_dir = pathlib.Path(core_pkg.__file__).parent
        for path in sorted(core_dir.glob("*.py")):
            for line in path.read_text().splitlines():
                stripped = line.strip()
                if stripped.startswith("import ") or stripped.startswith("from "):
                    self.assertNotIn("textual", stripped.lower(), path.name)
                    self.assertNotIn("termux", stripped.lower(), path.name)


if __name__ == "__main__":
    unittest.main()
