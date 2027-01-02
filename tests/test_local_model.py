"""Tests for the optional offline local-model fallback and its safety gates."""

from __future__ import annotations

import asyncio
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from jarvis_foss.core.local_model import (
    DEVELOPER_MESSAGE,
    IDLE_TIMEOUT,
    LocalModelClient,
    LocalModelError,
    arguments_grounded,
    build_request_payload,
    extract_calls,
    is_negated_request,
    is_question_request,
    parse_functiongemma_call,
    validate_model_call,
)
from jarvis_foss.core.responder import describe_model_action
from jarvis_foss.core.router import CommandRouter
from tests.fake_platform import FakePlatform


class _FakeProcess:
    def __init__(self, returncode: int | None = None) -> None:
        self.returncode = returncode
        self.terminated = False
        self.killed = False

    def terminate(self) -> None:
        self.terminated = True
        if self.returncode is None:
            self.returncode = 0

    def kill(self) -> None:
        self.killed = True
        self.returncode = -9

    async def wait(self) -> int | None:
        return self.returncode


class _FakeHttp:
    def __init__(self, content: str = "") -> None:
        self.content = content
        self.health_calls = 0
        self.chat_requests: list[tuple[str, dict, float]] = []
        self.model_id = "local-gguf"

    def __call__(self, url: str, payload=None, timeout: float = 120.0):
        if url.endswith("/health"):
            self.health_calls += 1
            return {"status": "ok"}
        if url.endswith("/v1/models"):
            return {"data": [{"id": self.model_id}]}
        if url.endswith("/v1/chat/completions"):
            self.chat_requests.append((url, payload, timeout))
            return {
                "choices": [
                    {"message": {"content": self.content}}
                ]
            }
        raise AssertionError(f"unexpected URL: {url}")


class FakeModelClient:
    """In-memory stand-in for LocalModelClient used by router tests."""

    def __init__(self, calls=None, error: Exception | None = None) -> None:
        self.calls = [] if calls is None else calls
        self.error = error
        self.queries: list[str] = []
        self.closed = 0

    async def query(self, text: str):
        self.queries.append(text)
        if self.error is not None:
            raise self.error
        return self.calls

    async def close(self) -> None:
        self.closed += 1


class TestLocalModelParsing(unittest.TestCase):
    def test_request_payload_matches_modeltest_format(self) -> None:
        payload = build_request_payload("how much juice?", "some-model")
        self.assertEqual(
            payload,
            {
                "model": "some-model",
                "messages": [
                    {
                        "role": "developer",
                        "content": DEVELOPER_MESSAGE,
                    },
                    {"role": "user", "content": "how much juice?"},
                ],
                "temperature": 0,
                "max_tokens": 256,
                "stream": False,
                "cache_prompt": True,
                "stop": ["<end_function_call>"],
            },
        )
        self.assertNotIn("tools", payload)
        self.assertEqual(
            DEVELOPER_MESSAGE,
            "You are a model that can do function calling with the "
            "following functions",
        )

    def test_parse_functiongemma_call_and_escaped_arguments(self) -> None:
        call = parse_functiongemma_call(
            "<start_function_call>call:toast.show{"
            "text:<escape>hello, world<escape>}"
            "<end_function_call>"
        )
        self.assertIsNotNone(call)
        self.assertEqual(call["name"], "toast.show")
        self.assertEqual(call["args"], {"text": "hello, world"})
        self.assertIsNone(call["parse_error"])

        typed = parse_functiongemma_call(
            "<start_function_call>call:torch.set{enabled:true}"
            "<end_function_call>"
        )
        self.assertEqual(typed["name"], "torch.set")
        self.assertEqual(typed["args"], {"enabled": True})

    def test_extract_calls_supports_content_and_tool_call_shapes(self) -> None:
        from_content = extract_calls(
            {
                "content": (
                    "<start_function_call>call:battery.get{}"
                    "<end_function_call>"
                )
            }
        )
        self.assertEqual(len(from_content), 1)
        self.assertEqual(from_content[0]["name"], "battery.get")
        self.assertEqual(from_content[0]["args"], {})

        from_tool_calls = extract_calls(
            {
                "tool_calls": [
                    {
                        "function": {
                            "name": "volume.set",
                            "arguments": '{"stream":"music","level":7}',
                        }
                    }
                ]
            }
        )
        self.assertEqual(len(from_tool_calls), 1)
        self.assertEqual(from_tool_calls[0]["name"], "volume.set")
        self.assertEqual(
            from_tool_calls[0]["args"], {"stream": "music", "level": 7}
        )

        from_function_call = extract_calls(
            {
                "function_call": {
                    "name": "clipboard.set",
                    "arguments": '{"text":"hi"}',
                }
            }
        )
        self.assertEqual(len(from_function_call), 1)
        self.assertEqual(from_function_call[0]["name"], "clipboard.set")
        self.assertEqual(from_function_call[0]["args"], {"text": "hi"})

        from_tag = extract_calls(
            {
                "content": (
                    '<tool_call>{"name":"contacts.find",'
                    '"arguments":{"name":"Alice"}}</tool_call>'
                )
            }
        )
        self.assertEqual(len(from_tag), 1)
        self.assertEqual(from_tag[0]["name"], "contacts.find")
        self.assertEqual(from_tag[0]["args"], {"name": "Alice"})

        self.assertEqual(extract_calls({"content": "no call here"}), [])

        multiple_content = extract_calls(
            {
                "content": (
                    "<start_function_call>call:battery.get{}"
                    "<end_function_call>"
                    "<start_function_call>call:torch.set{enabled:true}"
                    "<end_function_call>"
                )
            }
        )
        self.assertEqual(
            [call["name"] for call in multiple_content],
            ["battery.get", "torch.set"],
        )

    def test_negation_and_question_helpers(self) -> None:
        for text in (
            "never frobnicate the widget",
            "don't turn on the torch",
            "cant turn on the torch",
            "cannot turn on the torch",
            "no",
        ):
            with self.subTest(text=text):
                self.assertTrue(is_negated_request(text))
        self.assertFalse(is_negated_request("flick the torch on"))

        for text in (
            "how much juice do I have left",
            "what is the volume?",
            "is the wifi on",
            "is the torch on?",
            "flick the torch on?",
        ):
            with self.subTest(text=text):
                self.assertTrue(is_question_request(text))
        for text in (
            "flick the torch on",
            "can you turn the torch on",
            "could you turn the torch on",
        ):
            with self.subTest(text=text):
                self.assertFalse(is_question_request(text))

    def test_validation_rejects_unknown_bad_ungrounded_and_question_changes(
        self,
    ) -> None:
        valid = {"name": "torch.set", "args": {"enabled": True}}
        self.assertEqual(
            validate_model_call("flick the torch on", valid),
            ("torch.set", {"enabled": True}),
        )
        self.assertIsNone(
            validate_model_call(
                "flick the torch on",
                {"name": "not.real", "args": {}},
            )
        )
        self.assertIsNone(
            validate_model_call(
                "flick the torch on",
                {"name": "torch.set", "args": {"enabled": "maybe"}},
            )
        )
        self.assertIsNone(
            validate_model_call(
                "flick the torch on",
                {"name": "toast.show", "args": {"text": "secret"}},
            )
        )
        self.assertIsNone(
            validate_model_call(
                "flick the torch on",
                {
                    "name": "file.open",
                    "args": {"path": "/sdcard/secret.txt"},
                },
            )
        )
        self.assertIsNone(
            validate_model_call(
                "flick the torch on",
                {
                    "name": "contacts.find",
                    "args": {"name": "Alice"},
                },
            )
        )
        # Text that appears in the user's input is allowed.
        self.assertIsNotNone(
            validate_model_call(
                "flick the torch on",
                {
                    "name": "toast.show",
                    "args": {"text": "flick the torch on"},
                },
            )
        )

        # Read-only intents work on questions; changing ones do not.
        self.assertEqual(
            validate_model_call(
                "how much juice do I have left",
                {"name": "battery.get", "args": {}},
            ),
            ("battery.get", {}),
        )
        self.assertIsNone(
            validate_model_call(
                "how much juice do I have left",
                valid,
            )
        )
        # A real question still blocks a changing command, while a polite
        # request is allowed to proceed to confirmation.
        self.assertIsNone(
            validate_model_call("is the torch on?", valid)
        )
        self.assertEqual(
            validate_model_call("can you turn the torch on", valid),
            ("torch.set", {"enabled": True}),
        )
        # Negated input is never accepted even with a valid call.
        self.assertIsNone(
            validate_model_call("never turn the torch on", valid)
        )

    def test_arguments_grounded_normalizes_spacing_and_case(self) -> None:
        self.assertTrue(
            arguments_grounded(
                "Please send it to Fake   Alice now",
                {"target": "fake alice"},
            )
        )
        self.assertFalse(
            arguments_grounded("flick the torch on", {"target": "Dad"})
        )
        self.assertFalse(
            arguments_grounded(
                "flick the torch on", {"text": 123}
            )
        )


class TestLocalModelClient(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp_path = Path(self._tmp.name)
        self.model_path = self.tmp_path / "jarvis-q8_0.gguf"
        self.model_path.write_bytes(b"fake-gguf")

    async def _wait_until(self, predicate, timeout: float = 1.0) -> None:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while not predicate():
            if loop.time() >= deadline:
                self.fail("Timed out waiting for condition")
            await asyncio.sleep(0.01)

    async def test_starts_on_demand_sends_payload_and_stops_when_idle(self) -> None:
        process = _FakeProcess()
        commands: list[list[str]] = []

        def factory(command, log_handle):
            commands.append(list(command))
            return process

        http = _FakeHttp(
            "<start_function_call>call:battery.get{}"
            "<end_function_call>"
        )
        client = LocalModelClient(
            self.model_path,
            process_factory=factory,
            http_json=http,
            free_port=lambda: 43210,
            idle_timeout=0.05,
        )
        self.assertFalse(client.is_running)

        calls = await client.query("how much juice do I have left")
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["name"], "battery.get")
        self.assertEqual(calls[0]["args"], {})
        self.assertTrue(client.is_running)
        self.assertTrue(process is not None and not process.terminated)

        self.assertEqual(len(commands), 1)
        command = commands[0]
        self.assertEqual(command[0], "llama-server")
        self.assertEqual(command[command.index("-m") + 1], str(self.model_path))
        self.assertEqual(command[command.index("--host") + 1], "127.0.0.1")
        self.assertEqual(command[command.index("--port") + 1], "43210")
        self.assertIn("--jinja", command)
        self.assertIn("--cache-prompt", command)
        self.assertEqual(command[command.index("-c") + 1], "512")
        self.assertEqual(command[command.index("--cache-ram") + 1], "0")

        self.assertEqual(len(http.chat_requests), 1)
        url, payload, _timeout = http.chat_requests[0]
        self.assertTrue(url.endswith("/v1/chat/completions"))
        self.assertEqual(
            payload,
            build_request_payload(
                "how much juice do I have left", http.model_id
            ),
        )

        log_path = client._log_path
        self.assertIsNotNone(log_path)
        await self._wait_until(lambda: process.terminated)
        self.assertFalse(client.is_running)
        self.assertFalse(log_path.exists())

    async def test_optional_poll_and_thread_flags_follow_server_help(
        self,
    ) -> None:
        cases = (
            ("", False, False),
            ("--poll <0|1>", True, False),
            ("-t, --threads N", False, True),
            ("-t, --threads N\n--poll <ms>", True, True),
        )
        for help_text, want_poll, want_threads in cases:
            with self.subTest(help_text=help_text):
                process = _FakeProcess()
                commands: list[list[str]] = []

                def factory(command, log_handle, commands=commands):
                    commands.append(list(command))
                    return process

                with patch(
                    "jarvis_foss.core.local_model._server_help_text",
                    return_value=help_text,
                ):
                    client = LocalModelClient(
                        self.model_path,
                        process_factory=factory,
                        http_json=_FakeHttp(),
                        free_port=lambda: 43217,
                        idle_timeout=0.0,
                    )
                    await client.query("hello")
                    await client.close()
                command = commands[0]
                self.assertEqual("--poll" in command, want_poll)
                if want_poll:
                    self.assertEqual(
                        command[command.index("--poll") + 1], "0"
                    )
                self.assertEqual("-t" in command, want_threads)
                if want_threads:
                    self.assertEqual(
                        command[command.index("-t") + 1], "4"
                    )
                # Existing required flags are always present.
                self.assertIn("--jinja", command)
                self.assertEqual(command[command.index("-c") + 1], "512")
                self.assertEqual(
                    command[command.index("--cache-ram") + 1], "0"
                )

    async def test_records_load_and_request_timings(self) -> None:
        process = _FakeProcess()
        http = _FakeHttp(
            "<start_function_call>call:battery.get{}"
            "<end_function_call>"
        )

        def slow_http(url, payload=None, timeout=120.0):
            if url.endswith("/v1/chat/completions"):
                time.sleep(0.03)
            return http(url, payload, timeout)

        client = LocalModelClient(
            self.model_path,
            process_factory=lambda command, log_handle: process,
            http_json=slow_http,
            free_port=lambda: 43218,
            idle_timeout=0.0,
        )
        try:
            await client.query("first")
            self.assertIsNotNone(client.last_load_seconds)
            self.assertIsNotNone(client.last_request_seconds)
            assert client.last_load_seconds is not None
            assert client.last_request_seconds is not None
            self.assertGreaterEqual(client.last_load_seconds, 0.0)
            self.assertGreaterEqual(client.last_request_seconds, 0.025)

            await client.query("second")
            self.assertEqual(client.last_load_seconds, 0.0)
            self.assertGreaterEqual(client.last_request_seconds, 0.025)
        finally:
            await client.close()

    async def test_idle_timeout_is_two_minutes(self) -> None:
        self.assertEqual(IDLE_TIMEOUT, 120.0)
        client = LocalModelClient(self.model_path)
        self.assertEqual(client._idle_timeout, 120.0)

    async def test_reuses_running_server_and_close_stops_it(self) -> None:
        process = _FakeProcess()
        spawns = []

        def factory(command, log_handle):
            spawns.append(list(command))
            return process

        http = _FakeHttp(
            "<start_function_call>call:torch.set{enabled:true}"
            "<end_function_call>"
        )
        client = LocalModelClient(
            self.model_path,
            process_factory=factory,
            http_json=http,
            free_port=lambda: 43211,
            idle_timeout=30.0,
        )
        await client.query("turn it on")
        await client.query("turn it on again")
        self.assertEqual(len(spawns), 1)
        self.assertTrue(client.is_running)
        self.assertFalse(process.terminated)
        log_path = client._log_path
        self.assertIsNotNone(log_path)

        await client.close()
        self.assertFalse(client.is_running)
        self.assertTrue(process.terminated)
        self.assertFalse(log_path.exists())

    async def test_missing_model_file_is_reported_without_spawning(self) -> None:
        spawned = []

        def factory(command, log_handle):
            spawned.append(list(command))
            return _FakeProcess()

        client = LocalModelClient(
            self.tmp_path / "missing.gguf",
            process_factory=factory,
            idle_timeout=0.0,
        )
        with self.assertRaises(LocalModelError) as cm:
            await client.query("hello")
        message = str(cm.exception)
        self.assertIn("Local model not found", message)
        self.assertIn("missing.gguf", message)
        self.assertIn("does not download", message)
        self.assertEqual(spawned, [])

    async def test_missing_llama_server_binary_is_reported(self) -> None:
        client = LocalModelClient(
            self.model_path,
            server_bin="/nonexistent/llama-server",
            startup_timeout=0.1,
            idle_timeout=0.0,
        )
        with self.assertRaises(LocalModelError) as cm:
            await client.query("hello")
        self.assertIn("was not found", str(cm.exception))

    async def test_early_exit_reports_log_and_cleans_up(self) -> None:
        process = _FakeProcess(returncode=2)
        log_names: list[str] = []

        def factory(command, log_handle):
            log_names.append(log_handle.name)
            return process

        client = LocalModelClient(
            self.model_path,
            process_factory=factory,
            free_port=lambda: 43212,
            startup_timeout=1.0,
            idle_timeout=0.0,
        )
        with self.assertRaises(LocalModelError) as cm:
            await client.query("hello")
        self.assertIn("exited early", str(cm.exception))
        self.assertFalse(client.is_running)
        self.assertEqual(len(log_names), 1)
        self.assertFalse(Path(log_names[0]).exists())

    async def test_startup_timeout_stops_process(self) -> None:
        process = _FakeProcess()
        client = LocalModelClient(
            self.model_path,
            process_factory=lambda command, log_handle: process,
            free_port=lambda: 43213,
            startup_timeout=0.0,
            idle_timeout=0.0,
        )
        with self.assertRaises(LocalModelError) as cm:
            await client.query("hello")
        self.assertIn("did not become ready", str(cm.exception))
        self.assertTrue(process.terminated)
        self.assertFalse(client.is_running)

    async def test_request_timeout_and_http_error_are_reported(self) -> None:
        class TimeoutHttp:
            def __call__(self, url, payload=None, timeout=120.0):
                if url.endswith("/health"):
                    return {"status": "ok"}
                if url.endswith("/v1/models"):
                    return {"data": []}
                raise TimeoutError("socket timed out")

        process = _FakeProcess()
        client = LocalModelClient(
            self.model_path,
            process_factory=lambda command, log_handle: process,
            http_json=TimeoutHttp(),
            free_port=lambda: 43214,
            request_timeout=0.05,
            idle_timeout=0.0,
        )
        with self.assertRaises(LocalModelError) as cm:
            await client.query("hello")
        self.assertIn("timed out", str(cm.exception))
        await client.close()

        class ErrorHttp:
            def __call__(self, url, payload=None, timeout=120.0):
                if url.endswith("/health"):
                    return {"status": "ok"}
                if url.endswith("/v1/models"):
                    return {"data": []}
                raise RuntimeError("boom")

        process = _FakeProcess()
        client = LocalModelClient(
            self.model_path,
            process_factory=lambda command, log_handle: process,
            http_json=ErrorHttp(),
            free_port=lambda: 43215,
            idle_timeout=0.0,
        )
        with self.assertRaises(LocalModelError) as cm:
            await client.query("hello")
        self.assertIn("request failed: boom", str(cm.exception))
        await client.close()

    async def test_health_probe_retries_until_ready(self) -> None:
        process = _FakeProcess()
        attempts = {"health": 0}

        def http(url, payload=None, timeout=120.0):
            if url.endswith("/health"):
                attempts["health"] += 1
                if attempts["health"] < 3:
                    raise RuntimeError("not ready")
                return {"status": "ok"}
            if url.endswith("/v1/models"):
                return {"data": [{"id": "local"}]}
            return {
                "choices": [
                    {"message": {"content": ""}}
                ]
            }

        client = LocalModelClient(
            self.model_path,
            process_factory=lambda command, log_handle: process,
            http_json=http,
            free_port=lambda: 43216,
            startup_timeout=1.0,
            idle_timeout=0.0,
        )
        try:
            self.assertEqual(await client.query("hello"), [])
            self.assertGreaterEqual(attempts["health"], 3)
        finally:
            await client.close()


class TestModelConfirmationWording(unittest.TestCase):
    def test_actions_are_described_without_repeating_user_words(self) -> None:
        self.assertEqual(
            describe_model_action("torch.set", {"enabled": True}),
            "Turn the torch on",
        )
        self.assertEqual(
            describe_model_action("torch.set", {"enabled": False}),
            "Turn the torch off",
        )
        self.assertEqual(
            describe_model_action(
                "volume.set", {"stream": "music", "level": 7}
            ),
            "Set music volume to 7",
        )
        self.assertEqual(
            describe_model_action("brightness.set", {"level": 120}),
            "Set brightness to 120",
        )
        self.assertEqual(
            describe_model_action("vibrate", {"seconds": 1}),
            "Vibrate for 1 second",
        )
        self.assertEqual(
            describe_model_action("clipboard.set", {"text": "hello"}),
            'Copy "hello" to the clipboard',
        )
        self.assertEqual(
            describe_model_action("wifi.set", {"enabled": False}),
            "Turn Wi-Fi off",
        )
        self.assertEqual(
            describe_model_action("unregistered.intent", {}),
            "Run unregistered intent",
        )


class TestRouterLocalModelFallback(unittest.IsolatedAsyncioTestCase):
    async def test_parser_success_negation_and_disabled_never_call_model(
        self,
    ) -> None:
        # Parser success: model is not consulted.
        platform = FakePlatform()
        client = FakeModelClient(
            [{"name": "battery.get", "args": {}}]
        )
        router = CommandRouter(
            platform, local_model_enabled=True, local_model_client=client
        )
        response = await router.execute_raw("battery")
        self.assertTrue(response.ok)
        self.assertEqual(client.queries, [])

        # Negated input fails parsing but never reaches the model.
        platform = FakePlatform()
        client = FakeModelClient(
            [{"name": "battery.get", "args": {}}]
        )
        router = CommandRouter(
            platform, local_model_enabled=True, local_model_client=client
        )
        response = await router.execute_raw("never frobnicate the widget")
        self.assertFalse(response.ok)
        self.assertEqual(client.queries, [])
        self.assertEqual(platform.battery_calls, 0)

        # Off by default: parser failure stays a parse error.
        platform = FakePlatform()
        client = FakeModelClient(
            [{"name": "torch.set", "args": {"enabled": True}}]
        )
        router = CommandRouter(platform, local_model_client=client)
        self.assertFalse(router.local_model_enabled)
        response = await router.execute_raw("flick the torch on")
        self.assertFalse(response.ok)
        self.assertEqual(client.queries, [])
        self.assertEqual(platform.torch_calls, [])

    async def test_read_only_model_intent_on_question_runs_directly(self) -> None:
        platform = FakePlatform()
        client = FakeModelClient(
            [{"name": "battery.get", "args": {}}]
        )
        router = CommandRouter(
            platform, local_model_enabled=True, local_model_client=client
        )
        events: list[str] = []
        router.set_local_model_callbacks(
            lambda: events.append("start"),
            lambda: events.append("end"),
        )
        text = "how much juice do I have left"
        response = await router.execute_raw(text)
        self.assertTrue(response.ok, response.message)
        self.assertEqual(response.intent, "battery.get")
        self.assertIn("Battery: 50%", response.message)
        self.assertEqual(platform.battery_calls, 1)
        self.assertEqual(client.queries, [text])
        self.assertEqual(events, ["start", "end"])
        self.assertEqual(router.last_request.source["rule"], "local.model")
        self.assertEqual(router.last_request.source["match"], "smart")

    async def test_changing_intent_on_question_does_nothing(self) -> None:
        platform = FakePlatform()
        client = FakeModelClient(
            [{"name": "torch.set", "args": {"enabled": True}}]
        )
        router = CommandRouter(
            platform, local_model_enabled=True, local_model_client=client
        )
        response = await router.execute_raw(
            "what happens if we flick the torch"
        )
        self.assertFalse(response.ok)
        self.assertEqual(platform.torch_calls, [])
        self.assertIsNone(router.session.model_confirmation)
        self.assertEqual(len(client.queries), 1)

    async def test_changing_intent_asks_y_n_before_executing(self) -> None:
        platform = FakePlatform()
        client = FakeModelClient(
            [{"name": "torch.set", "args": {"enabled": True}}]
        )
        router = CommandRouter(
            platform, local_model_enabled=True, local_model_client=client
        )
        prompt = await router.execute_raw("flick the torch on")
        self.assertTrue(prompt.ok)
        self.assertEqual(prompt.intent, "session.confirm")
        self.assertEqual(prompt.message, "Turn the torch on? (y/n)")
        self.assertEqual(platform.torch_calls, [])
        self.assertIsNotNone(router.session.model_confirmation)
        self.assertEqual(
            router.session.model_confirmation.label, "Turn the torch on"
        )

        cancelled = await router.execute_raw("no")
        self.assertTrue(cancelled.ok)
        self.assertEqual(cancelled.message, "Cancelled.")
        self.assertIsNone(router.session.model_confirmation)
        self.assertEqual(platform.torch_calls, [])
        self.assertEqual(len(client.queries), 1)

        prompt = await router.execute_raw("flick the torch on")
        self.assertEqual(prompt.intent, "session.confirm")
        done = await router.execute_raw("y")
        self.assertTrue(done.ok, done.message)
        self.assertEqual(done.intent, "torch.set")
        self.assertIn("Torch turned ON", done.message)
        self.assertEqual(platform.torch_calls, [True])
        self.assertIsNone(router.session.model_confirmation)
        self.assertEqual(len(client.queries), 2)

    async def test_model_confirmation_strict_yes_and_cancel_next_input(
        self,
    ) -> None:
        platform = FakePlatform()
        client = FakeModelClient(
            [{"name": "torch.set", "args": {"enabled": True}}]
        )
        router = CommandRouter(
            platform, local_model_enabled=True, local_model_client=client
        )
        await router.execute_raw("flick the torch on")
        reply = await router.execute_raw("yes please")
        self.assertTrue(reply.ok)
        self.assertEqual(reply.message, "Cancelled.")
        self.assertEqual(platform.torch_calls, [])
        self.assertEqual(len(client.queries), 1)

    async def test_unknown_bad_ungrounded_and_multiple_calls_are_ignored(
        self,
    ) -> None:
        cases = (
            ("unknown", [{"name": "not.real", "args": {}}], "toast"),
            (
                "bad_args",
                [{"name": "torch.set", "args": {"enabled": "maybe"}}],
                "toast",
            ),
            (
                "ungrounded_text",
                [{"name": "toast.show", "args": {"text": "secret"}}],
                "toast",
            ),
            (
                "ungrounded_path",
                [
                    {
                        "name": "file.open",
                        "args": {"path": "/sdcard/secret.txt"},
                    }
                ],
                "toast",
            ),
            (
                "multiple",
                [
                    {"name": "battery.get", "args": {}},
                    {"name": "torch.set", "args": {"enabled": True}},
                ],
                "toast",
            ),
            ("empty", [], "toast"),
        )
        for label, calls, _kind in cases:
            with self.subTest(case=label):
                platform = FakePlatform()
                client = FakeModelClient(calls)
                router = CommandRouter(
                    platform,
                    local_model_enabled=True,
                    local_model_client=client,
                )
                response = await router.execute_raw("flick the torch on")
                self.assertFalse(response.ok)
                self.assertEqual(platform.torch_calls, [])
                self.assertEqual(platform.toast_texts, [])
                self.assertEqual(platform.battery_calls, 0)
                self.assertIsNone(router.session.model_confirmation)

    async def test_existing_call_and_sms_confirmation_flows_are_preserved(
        self,
    ) -> None:
        # Phone call: model resolves the contact, existing call confirm asks.
        platform = FakePlatform()
        client = FakeModelClient(
            [{"name": "call.request", "args": {"target": "Fake Alice"}}]
        )
        router = CommandRouter(
            platform, local_model_enabled=True, local_model_client=client
        )
        prompt = await router.execute_raw(
            "make the phone call Fake Alice"
        )
        self.assertTrue(prompt.ok)
        self.assertEqual(prompt.intent, "session.confirm")
        self.assertIn("Call Fake Alice", prompt.message)
        self.assertEqual(platform.call_calls, [])
        done = await router.execute_raw("yes")
        self.assertTrue(done.ok)
        self.assertEqual(platform.call_calls, ["555-0100"])

        # SMS: model resolves target, existing message draft + confirm ask.
        platform = FakePlatform()
        client = FakeModelClient(
            [{"name": "sms.request", "args": {"target": "Fake Alice"}}]
        )
        router = CommandRouter(
            platform, local_model_enabled=True, local_model_client=client
        )
        draft = await router.execute_raw(
            "make a text go to Fake Alice"
        )
        self.assertTrue(draft.ok)
        self.assertEqual(draft.intent, "session.followup")
        self.assertEqual(draft.message, "What should I say?")
        prompt = await router.execute_raw("hello there")
        self.assertTrue(prompt.ok)
        self.assertEqual(prompt.intent, "session.confirm")
        self.assertIn("Send SMS to Fake Alice", prompt.message)
        self.assertEqual(platform.send_sms_calls, [])
        done = await router.execute_raw("yes")
        self.assertTrue(done.ok)
        self.assertEqual(
            platform.send_sms_calls, [("555-0100", "Hello there")]
        )

    async def test_model_errors_are_reported_and_callbacks_always_end(self) -> None:
        cases = (
            (
                LocalModelError("Local model not found: /tmp/model.gguf"),
                "not_found",
                "Local model not found",
            ),
            (
                LocalModelError("Local model request timed out after 1s"),
                "timeout",
                "timed out",
            ),
            (
                LocalModelError("Local model request failed: boom"),
                "failed",
                "boom",
            ),
            (
                RuntimeError("boom"),
                "failed",
                "Local model error: boom",
            ),
        )
        for error, code, needle in cases:
            with self.subTest(code=code, error=str(error)):
                platform = FakePlatform()
                client = FakeModelClient(error=error)
                router = CommandRouter(
                    platform,
                    local_model_enabled=True,
                    local_model_client=client,
                )
                events: list[str] = []
                router.set_local_model_callbacks(
                    lambda: events.append("start"),
                    lambda: events.append("end"),
                )
                response = await router.execute_raw("flick the torch on")
                self.assertFalse(response.ok)
                self.assertEqual(response.error["code"], code)
                self.assertIn(needle, response.error["message"])
                self.assertEqual(events, ["start", "end"])
                self.assertEqual(platform.torch_calls, [])

    async def test_shutdown_closes_local_model_client(self) -> None:
        client = FakeModelClient()
        router = CommandRouter(
            FakePlatform(),
            local_model_enabled=True,
            local_model_client=client,
        )
        await router.shutdown()
        self.assertEqual(client.closed, 1)

        quiet_router = CommandRouter(FakePlatform())
        await quiet_router.shutdown()
        self.assertIsNone(quiet_router.local_model_client)


if __name__ == "__main__":
    unittest.main()
