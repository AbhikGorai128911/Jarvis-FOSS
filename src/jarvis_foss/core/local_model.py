"""Offline local-model fallback for Jarvis-FOSS.

Pure standard library; no Termux or UI imports.  A fine-tuned FunctionGemma
GGUF model is served by a local ``llama-server`` bound to 127.0.0.1 and is
only consulted after the deterministic parser fails.  The model never gets
the ``tools`` field: it returns FunctionGemma call text in the response
content, which is parsed and validated against the registry before use.
"""

from __future__ import annotations

import asyncio
import inspect
import json
import re
import shutil
import socket
import subprocess
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from time import monotonic
from typing import Any, Callable

from jarvis_foss.core.nlu.normalize import normalize
from jarvis_foss.core.registry import REGISTRY, RegistryError, validate_arguments

DEVELOPER_MESSAGE = (
    "You are a model that can do function calling with the following functions"
)
MODEL_FILENAME = "jarvis-q8_0.gguf"
LLAMA_SERVER_BIN = "llama-server"
CONTEXT_SIZE = 512
STARTUP_TIMEOUT = 300.0
REQUEST_TIMEOUT = 120.0
IDLE_TIMEOUT = 120.0

def _server_help_text(server_bin: str) -> str:
    """Return ``server_bin --help`` output, or an empty string on failure."""
    try:
        completed = subprocess.run(
            [server_bin, "--help"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return completed.stdout.decode("utf-8", errors="replace")


def _help_has_flag(help_text: str, flag: str) -> bool:
    """Return True when the server's help output documents ``flag``."""
    if not help_text:
        return False
    return (
        re.search(rf"(?<![\w-]){re.escape(flag)}(?![\w-])", help_text)
        is not None
    )


_FG_START = "<start_function_call>"
_FG_END = "<end_function_call>"
_FG_ESCAPE = "<escape>"
_INT_RE = re.compile(r"^[+-]?\d+$")
_FLOAT_RE = re.compile(
    r"^[+-]?(?:(?:\d+\.\d*|\.\d+)(?:[eE][+-]?\d+)?|\d+[eE][+-]?\d+)$"
)

#: Intents that only read information and never change device state.
READ_ONLY_INTENTS = frozenset(
    {
        "battery.get",
        "clipboard.get",
        "volume.get",
        "notifications.list",
        "wifi.get",
        "wifi.scan",
        "camera.info",
        "audio.info",
        "sensor.list",
        "sensor.light",
        "sensor.compass",
        "sensor.accelerometer",
        "sensor.magnetometer",
        "network.status",
        "location.get",
        "contacts.list",
        "contacts.find",
    }
)

#: Argument names whose values must be grounded in the user's own input.
_GROUNDED_ARG_NAMES = frozenset({"text", "question", "path", "name", "target"})

_QUESTION_STARTERS = frozenset(
    {
        "what",
        "whats",
        "how",
        "is",
        "are",
        "am",
        "was",
        "were",
        "do",
        "does",
        "did",
        "can",
        "could",
        "would",
        "will",
        "should",
        "may",
        "might",
        "where",
        "when",
        "why",
        "who",
        "whom",
        "whose",
        "which",
        "have",
        "has",
        "had",
    }
)

_NEGATION_WORDS = frozenset({"not", "never", "no"})
_NEGATION_CONTRACTIONS = frozenset(
    {
        "don't",
        "don’t",
        "dont",
        "can't",
        "can’t",
        "cant",
        "won't",
        "won’t",
        "wont",
        "cannot",
        "doesn't",
        "doesnt",
        "didn't",
        "didnt",
        "isn't",
        "isnt",
        "aren't",
        "arent",
        "shouldn't",
        "shouldnt",
        "couldn't",
        "couldnt",
        "wouldn't",
        "wouldnt",
    }
)


class LocalModelError(RuntimeError):
    """Raised when the local model cannot be used safely."""


@dataclass
class ModelCall:
    """One parsed FunctionGemma/tool call before registry validation."""

    name: str
    args: dict[str, Any] | None
    arguments_raw: Any = None
    parse_error: str | None = None


def local_model_path() -> Path:
    """Return the fixed local GGUF path (never downloaded by Jarvis)."""
    return Path.home() / ".local" / "share" / "jarvis" / "models" / MODEL_FILENAME


def build_request_payload(
    text: str, model_id: str = "local"
) -> dict[str, Any]:
    """Build the exact chat-completions payload used for the local model.

    No ``tools`` key is sent; the fine-tuned model emits FunctionGemma call
    text in ``message.content``.
    """
    return {
        "model": model_id,
        "messages": [
            {"role": "developer", "content": DEVELOPER_MESSAGE},
            {"role": "user", "content": text},
        ],
        "temperature": 0,
        "max_tokens": 256,
        "stream": False,
        "cache_prompt": True,
        "stop": ["<end_function_call>"],
    }


def _convert_fg_scalar(token: str) -> Any:
    value = token.strip()
    if value == "true":
        return True
    if value == "false":
        return False
    if value in ("null", "None"):
        return None
    if _INT_RE.match(value):
        try:
            return int(value)
        except ValueError:
            pass
    if _FLOAT_RE.match(value):
        try:
            return float(value)
        except ValueError:
            pass
    if (
        len(value) >= 2
        and value[0] == value[-1]
        and value[0] in ('"', "'")
    ):
        if value[0] == '"':
            try:
                parsed = json.loads(value)
                if isinstance(parsed, str):
                    return parsed
            except json.JSONDecodeError:
                pass
        return value[1:-1]
    return value


def _parse_fg_args(raw: str) -> tuple[dict[str, Any] | None, str | None]:
    """Parse FunctionGemma ``key:value,...`` argument text."""
    text = raw.strip()
    if not text:
        return {}, None
    args: dict[str, Any] = {}
    index = 0
    length = len(text)
    while index < length:
        while index < length and text[index] in " \t\r\n,":
            index += 1
        if index >= length:
            break
        colon = text.find(":", index)
        if colon == -1:
            return None, f"malformed arguments near {text[index:]!r}"
        key = text[index:colon].strip()
        if not key:
            return None, "empty argument name"
        index = colon + 1
        while index < length and text[index] in " \t\r\n":
            index += 1
        if text.startswith(_FG_ESCAPE, index):
            value_start = index + len(_FG_ESCAPE)
            value_end = text.find(_FG_ESCAPE, value_start)
            if value_end == -1:
                value = text[value_start:]
                index = length
            else:
                value = text[value_start:value_end]
                index = value_end + len(_FG_ESCAPE)
            args[key] = value
        else:
            next_comma = text.find(",", index)
            if next_comma == -1:
                token = text[index:]
                index = length
            else:
                token = text[index:next_comma]
                index = next_comma + 1
            args[key] = _convert_fg_scalar(token)
    return args, None


def _find_fg_closing_brace(content: str, start: int) -> int:
    index = start
    length = len(content)
    while index < length:
        if content.startswith(_FG_ESCAPE, index):
            end = content.find(_FG_ESCAPE, index + len(_FG_ESCAPE))
            if end == -1:
                return -1
            index = end + len(_FG_ESCAPE)
            continue
        if content.startswith(_FG_END, index):
            return -1
        if content[index] == "}":
            return index
        index += 1
    return -1


def parse_functiongemma_call(content: str) -> dict[str, Any] | None:
    """Parse the first <start_function_call>call:NAME{...} from content."""
    if not isinstance(content, str):
        return None
    start = content.find(_FG_START)
    if start == -1:
        return None
    position = start + len(_FG_START)
    if not content.startswith("call:", position):
        return None
    name_start = position + len("call:")
    brace = content.find("{", name_start)
    if brace == -1:
        return None
    name = content[name_start:brace].strip()
    if not name:
        return None
    close = _find_fg_closing_brace(content, brace + 1)
    if close == -1:
        raw_args = content[brace + 1 :]
        end_tag = raw_args.find(_FG_END)
        if end_tag != -1:
            raw_args = raw_args[:end_tag]
    else:
        raw_args = content[brace + 1 : close]
    args, error = _parse_fg_args(raw_args)
    return {
        "name": name,
        "args": args,
        "arguments_raw": raw_args,
        "parse_error": error,
    }


def _parse_arguments(raw: Any) -> tuple[dict[str, Any] | None, str | None]:
    if isinstance(raw, dict):
        return raw, None
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return {}, None
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            return None, f"invalid JSON arguments: {exc}"
        if not isinstance(parsed, dict):
            return None, "arguments JSON was not an object"
        return parsed, None
    return None, f"unsupported arguments type: {type(raw).__name__}"


def extract_calls(message: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract every model call from a chat-completions message."""
    calls: list[dict[str, Any]] = []
    tool_calls = message.get("tool_calls")
    if isinstance(tool_calls, list):
        for entry in tool_calls:
            if not isinstance(entry, dict):
                continue
            function = entry.get("function")
            if not isinstance(function, dict):
                function = entry
            name = function.get("name") or ""
            raw_args = function.get("arguments", entry.get("arguments"))
            args, error = _parse_arguments(raw_args)
            calls.append(
                {
                    "name": str(name),
                    "args": args,
                    "arguments_raw": raw_args,
                    "parse_error": error,
                }
            )
    if not calls:
        function_call = message.get("function_call")
        if isinstance(function_call, dict):
            name = function_call.get("name") or ""
            raw_args = function_call.get("arguments")
            args, error = _parse_arguments(raw_args)
            calls.append(
                {
                    "name": str(name),
                    "args": args,
                    "arguments_raw": raw_args,
                    "parse_error": error,
                }
            )
    if not calls:
        content = message.get("content")
        if isinstance(content, str):
            starts = [
                match.start()
                for match in re.finditer(re.escape(_FG_START), content)
            ]
            for start in starts:
                fg_call = parse_functiongemma_call(content[start:])
                if fg_call is not None:
                    calls.append(fg_call)
    if not calls:
        content = message.get("content")
        if isinstance(content, str) and "<tool_call>" in content:
            for match in re.finditer(
                r"<tool_call>\s*(\{.*?\})\s*</tool_call>",
                content,
                re.DOTALL,
            ):
                try:
                    parsed = json.loads(match.group(1))
                except json.JSONDecodeError:
                    continue
                if not isinstance(parsed, dict):
                    continue
                raw_args = parsed.get("arguments", parsed.get("parameters"))
                args, error = _parse_arguments(raw_args)
                calls.append(
                    {
                        "name": str(parsed.get("name") or ""),
                        "args": args,
                        "arguments_raw": raw_args,
                        "parse_error": error,
                    }
                )
    return calls


def is_negated_request(text: str) -> bool:
    """Return True when the input contains a negation."""
    tokens = normalize(text)
    if any(token in _NEGATION_WORDS for token in tokens):
        return True
    raw_tokens = re.findall(r"[a-z’']+", str(text).lower())
    for token in raw_tokens:
        if token in _NEGATION_CONTRACTIONS:
            return True
        if token.endswith("n't") or token.endswith("n’t"):
            return True
    return False


def is_question_request(text: str) -> bool:
    """Return True when the input is phrased as a question.

    Polite imperative requests such as "can you turn the torch on" are not
    questions even though they start with a modal verb.
    """
    stripped = str(text).strip()
    if stripped.endswith("?"):
        return True
    words = normalize(stripped)
    if not words or words[0] not in _QUESTION_STARTERS:
        return False
    if (
        words[0] in ("can", "could", "would", "will")
        and len(words) > 1
        and words[1] == "you"
    ):
        return False
    return True


def _normalize_grounding(value: Any) -> str:
    text = str(value).strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ('"', "'"):
        text = text[1:-1]
    return " ".join(text.casefold().split())


def arguments_grounded(
    user_text: str, args: dict[str, Any]
) -> bool:
    """Check text, names, and file arguments appear in the user input."""
    haystack = _normalize_grounding(user_text)
    for name, value in args.items():
        if name not in _GROUNDED_ARG_NAMES or value is None:
            continue
        if not isinstance(value, str):
            return False
        needle = _normalize_grounding(value)
        if not needle or needle not in haystack:
            return False
    return True


def validate_model_call(
    user_text: str, call: dict[str, Any]
) -> tuple[str, dict[str, Any]] | None:
    """Validate one model call with the registry and safety gates.

    Returns ``(intent, normalized_args)`` when allowed, otherwise ``None``.
    """
    if is_negated_request(user_text):
        return None
    if isinstance(call, ModelCall):
        raw_call = {
            "name": call.name,
            "args": call.args,
            "parse_error": call.parse_error,
        }
    elif isinstance(call, dict):
        raw_call = call
    else:
        return None
    if raw_call.get("parse_error"):
        return None
    name = raw_call.get("name")
    if not isinstance(name, str) or name not in REGISTRY:
        return None
    args = raw_call.get("args")
    if not isinstance(args, dict):
        return None
    try:
        normalized = validate_arguments(name, args)
    except RegistryError:
        return None
    if not arguments_grounded(user_text, normalized):
        return None
    if is_question_request(user_text) and name not in READ_ONLY_INTENTS:
        return None
    return name, normalized


def validate_call(
    intent: str, args: dict[str, Any] | None
) -> tuple[dict[str, Any] | None, str | None]:
    """Validate an intent/args pair against the registry."""
    if args is None:
        return None, "invalid arguments"
    if intent not in REGISTRY:
        return None, f"unknown intent: {intent}"
    try:
        normalized = validate_arguments(intent, args)
    except RegistryError as exc:
        return None, f"{exc.code}: {exc}"
    return normalized, None


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _http_json(
    url: str,
    payload: dict[str, Any] | None = None,
    timeout: float = 120.0,
) -> Any:
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        try:
            detail = exc.read().decode("utf-8", errors="replace")[:1000]
        except Exception:
            detail = ""
        raise RuntimeError(f"HTTP {exc.code}: {detail}") from None
    except urllib.error.URLError as exc:
        raise RuntimeError(str(exc.reason)) from None
    return json.loads(body)


class LocalModelClient:
    """On-demand llama-server manager for the local FunctionGemma model."""

    def __init__(
        self,
        model_path: Path | str | None = None,
        *,
        server_bin: str = LLAMA_SERVER_BIN,
        startup_timeout: float | None = None,
        request_timeout: float | None = None,
        idle_timeout: float | None = None,
        process_factory: Callable[..., Any] | None = None,
        http_json: Callable[..., Any] | None = None,
        free_port: Callable[[], int] | None = None,
    ) -> None:
        self._model_path = (
            Path(model_path).expanduser() if model_path is not None else None
        )
        self._server_bin = server_bin
        self._startup_timeout = float(
            STARTUP_TIMEOUT if startup_timeout is None else startup_timeout
        )
        self._request_timeout = float(
            REQUEST_TIMEOUT if request_timeout is None else request_timeout
        )
        self._idle_timeout = float(
            IDLE_TIMEOUT if idle_timeout is None else idle_timeout
        )
        self._process_factory = process_factory
        self._http = http_json or _http_json
        self._free_port = free_port or _free_port
        self._process: Any = None
        self._log_path: Path | None = None
        self._base_url: str | None = None
        self._model_id = "local"
        self._start_lock = asyncio.Lock()
        self._idle_task: asyncio.Task[None] | None = None
        self._stop_tasks: set[asyncio.Task[Any]] = set()
        self._inflight = 0
        self._help_text: str | None = None
        self._last_load_seconds: float | None = None
        self._last_request_seconds: float | None = None

    @property
    def model_path(self) -> Path:
        return self._model_path or local_model_path()

    @property
    def base_url(self) -> str | None:
        return self._base_url

    @property
    def is_running(self) -> bool:
        return self._process is not None

    @property
    def last_load_seconds(self) -> float | None:
        """Server/model load time measured for the most recent query."""
        return self._last_load_seconds

    @property
    def last_request_seconds(self) -> float | None:
        """Chat-completion request time measured for the most recent query."""
        return self._last_request_seconds

    def _server_help(self) -> str:
        if self._help_text is None:
            self._help_text = _server_help_text(self._server_bin)
        return self._help_text

    async def _default_spawn(self, command: list[str], log_handle: Any) -> Any:
        return await asyncio.create_subprocess_exec(
            *command,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=log_handle,
            stderr=asyncio.subprocess.STDOUT,
        )

    def _cancel_idle(self) -> None:
        task = self._idle_task
        self._idle_task = None
        if task is not None and task is not asyncio.current_task():
            if not task.done():
                task.cancel()

    def _schedule_idle(self) -> None:
        self._cancel_idle()
        if self._process is None or self._idle_timeout <= 0:
            return
        self._idle_task = asyncio.create_task(
            self._idle_after_timeout(self._idle_timeout)
        )

    async def _idle_after_timeout(self, delay: float) -> None:
        try:
            await asyncio.sleep(delay)
        except asyncio.CancelledError:
            return
        self._idle_task = None
        if self._inflight > 0 or self._process is None:
            return
        current = asyncio.current_task()
        if current is not None:
            self._stop_tasks.add(current)
        try:
            await self._stop_server()
        finally:
            if current is not None:
                self._stop_tasks.discard(current)

    def _log_tail(self) -> str:
        if self._log_path is None:
            return ""
        try:
            return self._log_path.read_text(
                encoding="utf-8", errors="replace"
            )[-4000:]
        except OSError:
            return ""

    async def _ensure_started(self) -> None:
        if (
            self._process is not None
            and getattr(self._process, "returncode", None) is None
            and self._base_url is not None
        ):
            return
        async with self._start_lock:
            if (
                self._process is not None
                and getattr(self._process, "returncode", None) is None
                and self._base_url is not None
            ):
                return
            if self._process is not None:
                # Reap a server that exited between requests and clear its log.
                await self._stop_server()
            model_path = self.model_path
            if not model_path.is_file():
                raise LocalModelError(
                    f"Local model not found: {model_path}. "
                    "Place the GGUF file there; Jarvis does not download models."
                )
            if self._process_factory is None and shutil.which(self._server_bin) is None:
                raise LocalModelError(
                    f"{self._server_bin} was not found. Install llama.cpp; "
                    "Jarvis does not download or run cloud models."
                )

            port = self._free_port()
            base_url = f"http://127.0.0.1:{port}"
            command = [
                self._server_bin,
                "-m",
                str(model_path),
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--jinja",
                "--cache-prompt",
                "-c",
                str(CONTEXT_SIZE),
                "--cache-ram",
                "0",
            ]
            help_text = self._server_help()
            if _help_has_flag(help_text, "--poll"):
                command.extend(["--poll", "0"])
            if _help_has_flag(help_text, "-t"):
                command.extend(["-t", "4"])
            log_file = tempfile.NamedTemporaryFile(
                prefix="jarvis-local-model-", suffix=".log", delete=False
            )
            log_path = Path(log_file.name)
            log_file.close()
            log_handle = open(log_path, "wb")
            try:
                spawn = self._process_factory or self._default_spawn
                process = spawn(command, log_handle)
                if inspect.isawaitable(process):
                    process = await process
            except Exception as exc:
                log_handle.close()
                try:
                    log_path.unlink()
                except OSError:
                    pass
                raise LocalModelError(
                    f"Could not start {self._server_bin}: {exc}"
                ) from None
            finally:
                try:
                    log_handle.close()
                except Exception:
                    pass

            self._process = process
            self._base_url = base_url
            self._log_path = log_path
            self._model_id = "local"
            loop = asyncio.get_running_loop()
            deadline = loop.time() + self._startup_timeout
            try:
                while loop.time() < deadline:
                    if getattr(process, "returncode", None) is not None:
                        tail = self._log_tail()
                        raise LocalModelError(
                            f"{self._server_bin} exited early "
                            f"({process.returncode}):\n{tail}"
                        )
                    remaining = max(0.05, deadline - loop.time())
                    probe_timeout = min(2.0, remaining)
                    try:
                        await asyncio.wait_for(
                            asyncio.to_thread(
                                self._http,
                                f"{base_url}/health",
                                None,
                                probe_timeout,
                            ),
                            timeout=probe_timeout + 0.5,
                        )
                        break
                    except Exception:
                        pass
                    remaining = deadline - loop.time()
                    if remaining <= 0:
                        break
                    await asyncio.sleep(min(0.05, remaining))
                else:
                    raise LocalModelError(
                        f"Local model server did not become ready within "
                        f"{self._startup_timeout:g}s"
                    )
                if loop.time() >= deadline and getattr(
                    process, "returncode", None
                ) is None:
                    # One final health probe at the deadline boundary.
                    try:
                        await asyncio.wait_for(
                            asyncio.to_thread(
                                self._http,
                                f"{base_url}/health",
                                None,
                                0.1,
                            ),
                            timeout=0.2,
                        )
                    except Exception:
                        raise LocalModelError(
                            f"Local model server did not become ready within "
                            f"{self._startup_timeout:g}s"
                        ) from None
                try:
                    models = await asyncio.wait_for(
                        asyncio.to_thread(
                            self._http,
                            f"{base_url}/v1/models",
                            None,
                            5.0,
                        ),
                        timeout=5.5,
                    )
                    entries = (
                        models.get("data")
                        if isinstance(models, dict)
                        else None
                    )
                    if (
                        entries
                        and isinstance(entries[0], dict)
                        and entries[0].get("id")
                    ):
                        self._model_id = str(entries[0]["id"])
                except Exception:
                    pass
            except BaseException:
                await self._stop_server()
                raise

    async def query(self, text: str) -> list[dict[str, Any]]:
        """Send one user phrase to the local model and return parsed calls."""
        self._cancel_idle()
        self._inflight += 1
        self._last_load_seconds = None
        self._last_request_seconds = None
        try:
            already_running = (
                self._process is not None
                and getattr(self._process, "returncode", None) is None
                and self._base_url is not None
            )
            load_started = monotonic()
            try:
                await self._ensure_started()
            finally:
                self._last_load_seconds = (
                    0.0
                    if already_running
                    else max(0.0, monotonic() - load_started)
                )
            base_url = self._base_url
            if base_url is None:
                raise LocalModelError("Local model server is not ready")
            payload = build_request_payload(text, self._model_id)
            request_started = monotonic()
            try:
                response = await asyncio.wait_for(
                    asyncio.to_thread(
                        self._http,
                        f"{base_url}/v1/chat/completions",
                        payload,
                        self._request_timeout,
                    ),
                    timeout=self._request_timeout + 1.0,
                )
            except (asyncio.TimeoutError, TimeoutError):
                raise LocalModelError(
                    f"Local model request timed out after "
                    f"{self._request_timeout:g}s"
                ) from None
            except Exception as exc:
                raise LocalModelError(
                    f"Local model request failed: {exc}"
                ) from None
            finally:
                self._last_request_seconds = max(
                    0.0, monotonic() - request_started
                )
            choices = (
                response.get("choices")
                if isinstance(response, dict)
                else None
            )
            if not isinstance(choices, list) or not choices:
                return []
            first = choices[0]
            if not isinstance(first, dict):
                return []
            message = first.get("message")
            if not isinstance(message, dict):
                return []
            return extract_calls(message)
        finally:
            self._inflight = max(0, self._inflight - 1)
            if self._process is not None and self._inflight == 0:
                self._schedule_idle()

    # Friendly alias for callers/tests.
    async def ask(self, text: str) -> list[dict[str, Any]]:
        return await self.query(text)

    async def _stop_server(self) -> None:
        self._cancel_idle()
        process = self._process
        log_path = self._log_path
        self._process = None
        self._log_path = None
        self._base_url = None
        if process is not None:
            if getattr(process, "returncode", None) is None:
                try:
                    process.terminate()
                except Exception:
                    pass
                try:
                    await asyncio.wait_for(process.wait(), timeout=5.0)
                except (asyncio.TimeoutError, TimeoutError):
                    try:
                        process.kill()
                    except Exception:
                        pass
                    try:
                        await asyncio.wait_for(process.wait(), timeout=2.0)
                    except Exception:
                        pass
                except Exception:
                    pass
            else:
                try:
                    await asyncio.wait_for(process.wait(), timeout=1.0)
                except Exception:
                    pass
        if log_path is not None:
            try:
                log_path.unlink()
            except OSError:
                pass

    async def close(self) -> None:
        """Stop the server and cancel idle shutdown immediately."""
        self._cancel_idle()
        current = asyncio.current_task()
        pending = [
            task
            for task in self._stop_tasks
            if task is not current and not task.done()
        ]
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        await self._stop_server()

    async def aclose(self) -> None:
        await self.close()


__all__ = [
    "CONTEXT_SIZE",
    "DEVELOPER_MESSAGE",
    "IDLE_TIMEOUT",
    "LLAMA_SERVER_BIN",
    "LocalModelClient",
    "LocalModelError",
    "MODEL_FILENAME",
    "ModelCall",
    "READ_ONLY_INTENTS",
    "REQUEST_TIMEOUT",
    "STARTUP_TIMEOUT",
    "arguments_grounded",
    "build_request_payload",
    "extract_calls",
    "is_negated_request",
    "is_question_request",
    "local_model_path",
    "parse_functiongemma_call",
    "validate_call",
    "validate_model_call",
]
