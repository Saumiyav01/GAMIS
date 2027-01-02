"""Ollama and deterministic mock providers with bounded, schema-validated JSON responses."""
from __future__ import annotations

import http.client
import ipaddress
import json
import math
import os
import re
import socket
import threading
import time
import urllib.parse
from contextlib import contextmanager
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Protocol, TypeVar

from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)


class LLMError(RuntimeError):
    pass


class OllamaConnectionError(LLMError):
    pass


class OllamaModelUnavailableError(LLMError):
    pass


class LLMProvider(Protocol):
    def generate_json(self, prompt: str, response_model: type[T], *, model: str | None = None) -> T: ...
    def list_models(self) -> tuple[str, ...]: ...
    def model_available(self, model: str) -> bool: ...


@dataclass(frozen=True)
class LLMConfiguration:
    provider: str = "ollama"
    endpoint: str = "http://localhost:11434"
    supervisor_model: str = "qwen2.5:7b"
    worker_model: str = "qwen2.5:7b"
    research_model: str | None = None
    analysis_model: str | None = None
    verification_model: str | None = None
    timeout_seconds: float = 90.0
    retries: int = 1
    temperature: float = 0.2
    context_tokens: int = 8192
    connect_timeout_seconds: float = 3.0
    max_output_tokens: int = 512

    @classmethod
    def from_environment(cls) -> "LLMConfiguration":
        _load_backend_env()
        return cls(provider=os.getenv("GAMIS_LLM_PROVIDER", "ollama").lower(),
                   endpoint=os.getenv("OLLAMA_HOST", "http://localhost:11434").rstrip("/"),
                   supervisor_model=os.getenv("GAMIS_SUPERVISOR_MODEL", "qwen2.5:7b"),
                   worker_model=os.getenv("GAMIS_WORKER_MODEL", "qwen2.5:7b"),
                   research_model=os.getenv("GAMIS_RESEARCH_MODEL") or None,
                   analysis_model=os.getenv("GAMIS_ANALYSIS_MODEL") or None,
                   verification_model=os.getenv("GAMIS_VERIFICATION_MODEL") or None,
                   timeout_seconds=float(os.getenv("GAMIS_LLM_TIMEOUT", "90")),
                   retries=int(os.getenv("GAMIS_LLM_RETRIES", "1")),
                   temperature=float(os.getenv("GAMIS_LLM_TEMPERATURE", "0.2")),
                   context_tokens=int(os.getenv("GAMIS_LLM_CONTEXT_TOKENS", "8192")),
                   connect_timeout_seconds=float(os.getenv("GAMIS_LLM_CONNECT_TIMEOUT", "3")),
                   max_output_tokens=int(os.getenv("GAMIS_LLM_MAX_OUTPUT_TOKENS", "512")))

    def model_for_role(self, role: str) -> str:
        role_models = {"evidence-reader": self.research_model, "intel-analyst": self.analysis_model,
                       "responder": self.verification_model}
        if role not in role_models:
            raise ValueError(f"unknown worker role {role!r}")
        return role_models[role] or self.worker_model


def _load_backend_env(env_file: Path | None = None) -> None:
    """Load backend/.env like dotenv without overriding the caller's environment."""
    env_file = env_file or Path(__file__).resolve().parents[2] / ".env"
    try:
        lines = env_file.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return
    for raw_line in lines:
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        name, separator, value = line.partition("=")
        name, value = name.strip(), value.strip()
        if not separator or not name or not name.replace("_", "").isalnum():
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        elif " #" in value:
            value = value.split(" #", 1)[0].rstrip()
        os.environ.setdefault(name, value)


@dataclass(frozen=True)
class ModelIdentity:
    model: str
    digest: str | None = None
    ollama_version: str | None = None


@dataclass(frozen=True)
class InferenceAttempt:
    status: str
    latency_ms: float
    prompt_tokens: int | None
    completion_tokens: int | None

    @property
    def total_tokens(self) -> int | None:
        if self.prompt_tokens is None or self.completion_tokens is None:
            return None
        return self.prompt_tokens + self.completion_tokens


class _OllamaTimeout(OllamaConnectionError):
    pass


class _InvalidResponse(LLMError):
    pass


@contextmanager
def _open_ollama(request: urllib.request.Request, *, timeout: float, connect_timeout: float):
    url = urllib.parse.urlsplit(request.full_url)
    connection_type = http.client.HTTPSConnection if url.scheme == "https" else http.client.HTTPConnection
    connection = connection_type(url.hostname, url.port, timeout=connect_timeout)
    started = time.monotonic()
    timer = None
    timed_out = threading.Event()
    try:
        connection.connect()
        remaining = timeout - (time.monotonic() - started)
        if remaining <= 0:
            raise TimeoutError("Ollama request deadline exceeded")
        sock = connection.sock
        sock.settimeout(remaining)

        def stop_at_deadline():
            timed_out.set()
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

        timer = threading.Timer(remaining, stop_at_deadline)
        timer.daemon = True
        timer.start()
        connection.request(request.get_method(), url.path, body=request.data, headers=dict(request.header_items()))
        with connection.getresponse() as response:
            if response.status == 404 and url.path == "/api/chat":
                raise OllamaModelUnavailableError("Ollama could not load the requested model")
            if response.status >= 500 or response.status in (408, 429):
                raise OllamaConnectionError(f"Ollama returned HTTP {response.status}")
            if response.status != 200:
                raise LLMError(f"Ollama rejected the request with HTTP {response.status}")
            yield response
        if timed_out.is_set():
            raise TimeoutError("Ollama request deadline exceeded")
    except (OSError, http.client.HTTPException) as exc:
        if timed_out.is_set():
            raise TimeoutError("Ollama request deadline exceeded") from exc
        raise
    finally:
        if timer is not None:
            timer.cancel()
        connection.close()


def _local_endpoint(endpoint: str) -> str:
    url = urllib.parse.urlsplit(endpoint)
    if (url.scheme not in {"http", "https"} or url.path not in {"", "/"} or url.query or url.fragment
            or url.username is not None or url.password is not None):
        raise ValueError("Ollama endpoint must be a loopback HTTP(S) origin")
    try:
        host = ipaddress.ip_address("127.0.0.1" if url.hostname == "localhost" else url.hostname or "")
        port = url.port
    except ValueError as exc:
        raise ValueError("Ollama endpoint must be a loopback HTTP(S) origin") from exc
    if not host.is_loopback or "%" in str(host) or port == 0:
        raise ValueError("Ollama endpoint must be a loopback HTTP(S) origin")
    authority = f"[{host}]" if host.version == 6 else str(host)
    return f"{url.scheme}://{authority}" + (f":{port}" if port else "")


def _local_model_name(model: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9_./:-]{1,200}", model)) and not re.search(
        r"(?:[:/-]cloud|@|\.\.)", model, re.IGNORECASE)


def _reported_tokens(data: dict, field: str) -> int | None:
    count = data.get(field)
    return count if type(count) is int and 0 <= count <= 1_000_000_000 else None


class OllamaProvider:
    def __init__(self, endpoint: str = "http://localhost:11434", *, timeout_seconds: float = 90,
                 retries: int = 1, temperature: float = 0.2, context_tokens: int = 8192,
                 connect_timeout_seconds: float = 3, max_output_tokens: int = 512):
        if (not math.isfinite(timeout_seconds) or timeout_seconds <= 0
                or not math.isfinite(connect_timeout_seconds) or connect_timeout_seconds <= 0
                or not 0 <= retries <= 5 or not 512 <= context_tokens <= 131_072
                or not 32 <= max_output_tokens <= 8192 or not 0 <= temperature <= 2):
            raise ValueError("invalid Ollama timeout, retry count, temperature, or token limit")
        self.endpoint, self.timeout_seconds = _local_endpoint(endpoint), timeout_seconds
        self.connect_timeout_seconds = connect_timeout_seconds
        self.retries, self.temperature = retries, temperature
        self.context_tokens, self.max_output_tokens = context_tokens, max_output_tokens
        self._identities: dict[str, ModelIdentity] = {}

    def list_models(self) -> tuple[str, ...]:
        data = self._metadata("/api/tags")
        models = data.get("models")
        if not isinstance(models, list):
            raise LLMError("Ollama returned an invalid model list")
        local = {item["name"]: item for item in models if isinstance(item, dict)
                 and isinstance(item.get("name"), str) and _local_model_name(item["name"])
                 and not item.get("remote_host") and not item.get("remote_model")
                 and not item.get("cloud")}
        version = None
        if any(isinstance(item.get("digest"), str) for item in local.values()):
            try:
                version = self._metadata("/api/version").get("version")
            except LLMError:
                pass  # Older daemons may lack version metadata.
        version = version if isinstance(version, str) and re.fullmatch(r"[A-Za-z0-9.+-]{1,80}", version) else None
        self._identities = {name: ModelIdentity(name, item.get("digest") if isinstance(item.get("digest"), str)
                                                and re.fullmatch(r"(?:sha256:)?[0-9a-f]{64}", item["digest"])
                                                else None, version) for name, item in local.items()}
        return tuple(sorted(local))

    def identity(self, model: str) -> ModelIdentity:
        return self._identities.get(model, ModelIdentity(model))

    def model_available(self, model: str) -> bool:
        if not model:
            raise ValueError("model name is required")
        return model in self.list_models()

    def require_model(self, model: str) -> None:
        if not self.model_available(model):
            raise OllamaModelUnavailableError(
                f"Ollama model {model!r} is not installed at {self.endpoint}; run `ollama pull {model}` "
                "or configure GAMIS_SUPERVISOR_MODEL / GAMIS_WORKER_MODEL.")

    def generate_json(self, prompt: str, response_model: type[T], *, model: str | None = None,
                      reserve: Callable[[int, int, int], tuple[int, float]] | None = None,
                      record: Callable[[int, InferenceAttempt], None] | None = None,
                      validate: Callable[[T], T] | None = None,
                      format_schema: dict | None = None) -> T:
        if not model or not _local_model_name(model):
            raise OllamaModelUnavailableError("a local Ollama model tag must be selected")
        if not prompt.strip():
            raise ValueError("prompt cannot be empty")
        for retry in range(self.retries + 1):
            attempt_prompt = prompt
            if retry:
                attempt_prompt += ("\nReturn one complete schema-valid JSON object. Include every required property "
                                   "and use only the permitted references and values above.")
            estimated_prompt = max(1, (len(attempt_prompt.encode("utf-8")) + 3) // 4)
            if estimated_prompt + self.max_output_tokens > self.context_tokens:
                raise LLMError("prompt and generation allowance exceed the configured context")
            context, timeout = (self.context_tokens, self.timeout_seconds) if reserve is None else reserve(
                retry, estimated_prompt, self.max_output_tokens)
            started = time.monotonic()
            data = {}
            status = "PROVIDER_FAILURE"
            try:
                data = self._request("/api/chat", {"model": model, "stream": False,
                    "format": format_schema if format_schema is not None else response_model.model_json_schema(),
                    "messages": [{"role": "user", "content": attempt_prompt}],
                    "options": {"num_ctx": context, "temperature": self.temperature,
                                "num_predict": self.max_output_tokens}}, timeout=timeout)
                status = "INVALID_OUTPUT"
                if data.get("done_reason") == "length" or data.get("done") is not True:
                    status = "TRUNCATED"
                    raise _InvalidResponse("Ollama returned an incomplete or truncated generation")
                reported_model = data.get("model")
                if not isinstance(reported_model, str) or reported_model not in {model, f"{model}:latest"}:
                    status = "MODEL_MISMATCH"
                    raise LLMError("Ollama reported a different model than the configured local model")
                message = data.get("message")
                if not isinstance(message, dict) or not isinstance(message.get("content"), str) or message.get("tool_calls"):
                    raise _InvalidResponse("Ollama response does not contain a structured text result")
                try:
                    result = response_model.model_validate_json(message["content"])
                except ValidationError as exc:
                    kinds = ", ".join(sorted({error["type"] for error in exc.errors(include_input=False,
                                                                                    include_context=False)}))
                    raise _InvalidResponse(
                        f"Ollama returned output that does not match {response_model.__name__} ({kinds})") from None
                if validate is not None:
                    try:
                        result = validate(result)
                    except ValueError:
                        raise _InvalidResponse(f"Ollama {response_model.__name__} violated scoped output constraints") from None
                status = "SUCCEEDED"
                return result
            except (OllamaConnectionError, _InvalidResponse) as exc:
                if isinstance(exc, _OllamaTimeout):
                    status = "TIMEOUT"
                elif isinstance(exc, _InvalidResponse) and status == "PROVIDER_FAILURE":
                    status = "INVALID_OUTPUT"
                if retry == self.retries:
                    raise
            finally:
                if record is not None:
                    record(retry, InferenceAttempt(status, (time.monotonic() - started) * 1000,
                        _reported_tokens(data, "prompt_eval_count"), _reported_tokens(data, "eval_count")))
        raise AssertionError("Ollama attempt loop ended without a result")

    def _metadata(self, path: str) -> dict:
        for retry in range(self.retries + 1):
            try:
                return self._request(path, {}, timeout=min(self.timeout_seconds, 5))
            except OllamaConnectionError:
                if retry == self.retries:
                    raise
        raise AssertionError("Ollama metadata attempt loop ended without a result")

    def _request(self, path: str, payload: dict, *, timeout: float) -> dict:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload else None
        request = urllib.request.Request(self.endpoint + path, data=body, headers={"Content-Type": "application/json"})
        try:
            with _open_ollama(request, timeout=timeout, connect_timeout=min(timeout, self.connect_timeout_seconds)) as response:
                raw = response.read(2_000_001)
        except TimeoutError:
            raise _OllamaTimeout(f"Ollama request timed out at {self.endpoint}{path}") from None
        except (OSError, http.client.HTTPException):
            raise OllamaConnectionError(
                f"Ollama connection or timeout at {self.endpoint}{path}. Start Ollama (or run `ollama serve`) and retry.") from None
        if len(raw) > 2_000_000:
            raise _InvalidResponse("Ollama response exceeds the 2 MB response limit")
        try:
            result = json.loads(raw)
        except (UnicodeError, ValueError, RecursionError):
            raise _InvalidResponse("Ollama returned an invalid JSON response") from None
        if not isinstance(result, dict):
            raise _InvalidResponse("Ollama returned a non-object response")
        return result


class MockProvider:
    """Deterministic local provider; no network, external API, or model is used."""

    _registered_dataset = False

    def __init__(self, *, registered_dataset: bool = False):
        self._registered_dataset = registered_dataset

    def list_models(self) -> tuple[str, ...]:
        return ("gamis-deterministic-mock",)

    def model_available(self, model: str) -> bool:
        return model in self.list_models()

    def generate_json(self, prompt: str, response_model: type[T], *, model: str | None = None) -> T:
        if model not in (None, "gamis-deterministic-mock"):
            raise LLMError(f"mock provider does not implement model {model!r}")
        model_name = response_model.__name__
        if model_name == "MissionPlan":
            raw = {"tasks": [
                {"task_id": "research", "worker_role": "evidence-reader",
                 "objective": ("Collect authorized registered events." if self._registered_dataset else
                               "Collect relevant synthetic network and authentication event evidence."),
                 "success_criteria": ["Cite gateway receipts and source event identifiers."], "depends_on": []},
                {"task_id": "analysis", "worker_role": "intel-analyst",
                 "objective": "Analyze the collected records for patterns and alternative explanations.",
                 "success_criteria": ["Distinguish observations from interpretation."], "depends_on": ["research"]},
                {"task_id": "verification", "worker_role": "responder",
                 "objective": "Verify claims against source records and identify evidence gaps.",
                 "success_criteria": ["Check claims against source evidence."], "depends_on": ["analysis"]}]}
        elif model_name == "LLMWorkerOutput":
            evidence_ids = _prompt_evidence_ids(prompt)
            if not evidence_ids:
                raise LLMError("mock worker requires at least one gateway-collected evidence item")
            if self._registered_dataset:
                text = "The gateway returned the cited registered observation. Its factual interpretation requires review."
            elif "role: responder" in prompt.lower():
                text = "Available synthetic records support a possible security incident, but do not establish attribution or impact."
            elif "role: intel-analyst" in prompt.lower():
                text = "Repeated failed logins followed by a successful login from the same source are suspicious."
            else:
                text = "Synthetic logs contain repeated failed login events and a subsequent successful login."
            raw = {"summary": text, "claims": [{
                "statement": text, "confidence": 0.75, "supporting_evidence_ids": [evidence_ids[0]],
                "contradicting_evidence_ids": [], "rationale": "Deterministic mock assessment of synthetic evidence."
            }], "limitations": ["Only synthetic log and intelligence sources are available."],
                   "missing_information": ["Production telemetry and impact evidence are unavailable."]}
            if self._registered_dataset:
                raw["claims"][0]["rationale"] = "Deterministic receipt citation for a registered record."
                raw["limitations"] = ["Mock provider reports receipt-linked observations and leaves factual interpretation unverified."]
                raw["missing_information"] = []
        elif model_name == "LLMFinalAssessment":
            evidence_ids = _prompt_evidence_ids(prompt)
            if not evidence_ids:
                raise LLMError("mock final assessment requires gateway-collected evidence")
            text = ("The synthetic evidence indicates suspicious authentication activity, but is insufficient "
                    "to confirm real-world impact or attribution.")
            raw = {"executive_summary": text, "conclusion": text, "claims": [{
                "statement": "Synthetic records show potentially suspicious authentication activity.",
                "confidence": 0.7, "supporting_evidence_ids": evidence_ids[:3],
                "contradicting_evidence_ids": [], "rationale": "Based only on cited synthetic records."
            }], "missing_information": ["Real environment telemetry", "Confirmed impact and attribution"],
                   "limitations": ["Mock provider; no model inference was performed."], "confidence": 0.7}
            if self._registered_dataset:
                observation = "The cited records are available for governed evidence review."
                raw.update(executive_summary=observation, conclusion=observation, missing_information=[])
                raw["claims"][0].update(statement=observation, rationale="Deterministic citation of registered observations.")
        else:
            raise LLMError(f"mock provider does not implement structured response {model_name}")
        try:
            return response_model.model_validate(raw)
        except ValidationError as exc:
            raise LLMError(f"mock provider fixture does not match {model_name}: {exc}") from exc


def _prompt_evidence_ids(prompt: str) -> list[str]:
    marker = "Available evidence IDs: "
    try:
        return json.loads(prompt.split(marker, 1)[1].splitlines()[0])
    except (IndexError, json.JSONDecodeError) as exc:
        raise LLMError("prompt did not provide a valid available-evidence list") from exc


def create_provider(configuration: LLMConfiguration | None = None) -> LLMProvider:
    configuration = configuration or LLMConfiguration.from_environment()
    if configuration.provider == "mock":
        return MockProvider()
    if configuration.provider == "ollama":
        return OllamaProvider(configuration.endpoint, timeout_seconds=configuration.timeout_seconds,
                              retries=configuration.retries, temperature=configuration.temperature,
                              context_tokens=configuration.context_tokens,
                              connect_timeout_seconds=configuration.connect_timeout_seconds,
                              max_output_tokens=configuration.max_output_tokens)
    raise LLMError(f"unsupported LLM provider {configuration.provider!r}; use 'mock' or 'ollama'")
