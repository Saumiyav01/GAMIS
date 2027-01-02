from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from http.cookies import CookieError, SimpleCookie
from typing import Any
from urllib.parse import urlsplit

from fastapi.responses import JSONResponse

SESSION_COOKIE = "gamis_session"
SESSION_SECONDS = 8 * 60 * 60
MAX_REQUEST_BYTES = 64 * 1024
MAX_DATASET_BYTES = 16 * 1024 * 1024


@dataclass(frozen=True)
class Authenticator:
    enabled: bool = False
    username: str = ""
    password: str = ""
    secret: bytes = b""
    secure_cookie: bool = False

    @classmethod
    def from_environment(cls) -> "Authenticator":
        production = os.getenv("GAMIS_ENV", "development").lower() == "production"
        username = os.getenv("GAMIS_DEMO_USERNAME", "")
        password = os.getenv("GAMIS_DEMO_PASSWORD", "")
        secret = os.getenv("GAMIS_SESSION_SECRET", "")
        enabled = production or bool(username or password or secret)
        if not enabled:
            return cls()
        if not username or len(username) > 128:
            raise RuntimeError("GAMIS_DEMO_USERNAME must be configured for authenticated access")
        if len(password) < 16:
            raise RuntimeError("GAMIS_DEMO_PASSWORD must contain at least 16 characters")
        if len(secret.encode("utf-8")) < 32:
            raise RuntimeError("GAMIS_SESSION_SECRET must contain at least 32 bytes")
        return cls(True, username, password, secret.encode("utf-8"), production)

    def login(self, username: str, password: str) -> str | None:
        if not (hmac.compare_digest(username.encode("utf-8"), self.username.encode("utf-8"))
                and hmac.compare_digest(password.encode("utf-8"), self.password.encode("utf-8"))):
            return None
        expires = int(time.time()) + SESSION_SECONDS
        nonce = secrets.token_urlsafe(32)
        message = f"{expires}.{nonce}".encode("ascii")
        signature = hmac.new(self.secret, b"session:" + message, hashlib.sha256).hexdigest()
        return f"{expires}.{nonce}.{signature}"

    def session_valid(self, token: str | None) -> bool:
        if not self.enabled:
            return True
        if not token or len(token) > 256 or not token.isascii():
            return False
        try:
            expires_text, nonce, signature = token.split(".", 2)
            expires = int(expires_text)
        except (ValueError, TypeError):
            return False
        if (len(signature) != 64 or expires <= int(time.time())
                or expires > int(time.time()) + SESSION_SECONDS + 60):
            return False
        message = f"{expires}.{nonce}".encode("ascii")
        expected = hmac.new(self.secret, b"session:" + message, hashlib.sha256).hexdigest()
        return hmac.compare_digest(signature, expected)

    def csrf_token(self, session: str) -> str:
        return hmac.new(self.secret, b"csrf:" + session.encode("ascii"), hashlib.sha256).hexdigest()


def cors_origins() -> list[str]:
    configured = os.getenv("GAMIS_CORS_ORIGINS")
    if configured is None:
        if os.getenv("GAMIS_ENV", "development").lower() == "production":
            return []
        return ["http://localhost:8000", "http://127.0.0.1:8000",
                "http://localhost:5173", "http://127.0.0.1:5173"]
    origins = [origin.strip() for origin in configured.split(",") if origin.strip()]
    for origin in origins:
        parsed = urlsplit(origin)
        if (origin == "*" or parsed.scheme not in {"http", "https"} or not parsed.netloc
                or parsed.path or parsed.query or parsed.fragment or origin.rstrip("/") != origin):
            raise RuntimeError("GAMIS_CORS_ORIGINS must contain only explicit HTTP(S) origins")
        if parsed.scheme != "https" and parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise RuntimeError("non-local GAMIS_CORS_ORIGINS entries must use HTTPS")
    return origins


@dataclass
class _RateWindow:
    requests: deque[float] = field(default_factory=deque)


class _RateLimiter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._windows: dict[str, _RateWindow] = defaultdict(_RateWindow)

    def allow(self, key: str, limit: int, window_seconds: float) -> bool:
        now = time.monotonic()
        with self._lock:
            if len(self._windows) > 4096:
                cutoff = now - window_seconds
                self._windows = defaultdict(
                    _RateWindow,
                    {item: window for item, window in self._windows.items()
                     if window.requests and window.requests[-1] > cutoff},
                )
            window = self._windows[key]
            while window.requests and window.requests[0] <= now - window_seconds:
                window.requests.popleft()
            if len(window.requests) >= limit:
                return False
            window.requests.append(now)
            return True


def _client_key(scope: dict[str, Any]) -> str:
    client = scope.get("client")
    return str(client[0]) if client else "unknown"


def _rate_policy(method: str, path: str) -> tuple[str, int, float] | None:
    if method == "POST" and path in {"/api/datasets/import", "/api/datasets/missions", "/api/datasets/receipts"}:
        return "dataset-write", 20, 60
    if method == "POST" and path.startswith("/api/dashboard/demos/"):
        return "controlled-demo", 12, 60
    if method == "POST" and path == "/api/auth/login":
        return "login", 10, 60
    if method == "POST" and path == "/api/missions":
        return "mission-submit", 5, 60
    if method == "POST" and path.endswith("/resume"):
        return "mission-resume", 5, 60
    if method == "GET" and path == "/api/models":
        return "models", 30, 60
    if method == "GET" and path == "/api/ledger/verify":
        return "ledger-verify", 10, 60
    if method == "GET" and (path == "/api/evidence" or path.endswith("/evidence")):
        return "evidence", 30, 60
    return None


class RequestSecurityMiddleware:
    def __init__(self, app: Any, *, authenticator: Authenticator):
        self.app = app
        self.authenticator = authenticator
        self.limiter = _RateLimiter()

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        method = scope.get("method", "GET").upper()
        headers = {key.lower(): value for key, value in scope.get("headers", ())}
        if path.startswith("/api/datasets/") and method != "OPTIONS":
            peer = (scope.get("client") or (None,))[0]
            if not self.authenticator.enabled or peer not in {"127.0.0.1", "::1"}:
                await self._error(scope, receive, send, 403, "LOCAL_AUTHENTICATION_REQUIRED",
                                  "Dataset access requires an authenticated local session.")
                return
        body_limit = MAX_DATASET_BYTES if method == "POST" and path == "/api/datasets/import" else MAX_REQUEST_BYTES
        limit_message = f"Request body exceeds the {body_limit // 1024} KiB limit."
        content_length = headers.get(b"content-length")
        if content_length:
            try:
                if int(content_length) > body_limit:
                    await self._error(scope, receive, send, 413, "REQUEST_TOO_LARGE",
                                      limit_message)
                    return
            except ValueError:
                await self._error(scope, receive, send, 400, "INVALID_CONTENT_LENGTH",
                                  "Request content length is invalid.")
                return

        if method != "OPTIONS" and self._requires_auth(path) and self.authenticator.enabled:
            session = self._cookie(headers.get(b"cookie"))
            if not self.authenticator.session_valid(session):
                await self._error(scope, receive, send, 401, "AUTHENTICATION_REQUIRED",
                                  "Sign in to access the GAMIS API.")
                return
            if method not in {"GET", "HEAD"} and path != "/api/auth/login":
                csrf = headers.get(b"x-csrf-token", b"")
                expected_csrf = self.authenticator.csrf_token(session or "").encode("ascii")
                if not hmac.compare_digest(csrf, expected_csrf):
                    await self._error(scope, receive, send, 403, "CSRF_TOKEN_REQUIRED",
                                      "Refresh your authenticated session and retry the request.")
                    return

        policy = _rate_policy(method, path)
        if policy is not None:
            category, limit, seconds = policy
            key = f"{_client_key(scope)}:{category}"
            if not self.limiter.allow(key, limit, seconds):
                await self._error(scope, receive, send, 429, "RATE_LIMITED",
                                  "Too many requests. Wait briefly and try again.",
                                  headers={"Retry-After": str(int(seconds))})
                return

        received_bytes = 0

        async def limited_receive() -> dict[str, Any]:
            nonlocal received_bytes
            message = await receive()
            if message["type"] == "http.request":
                received_bytes += len(message.get("body", b""))
                if received_bytes > body_limit:
                    raise _RequestTooLarge
            return message

        async def secure_send(message: dict[str, Any]) -> None:
            if message["type"] == "http.response.start" and path.startswith("/api/"):
                response_headers = list(message.get("headers", ()))
                if not any(key.lower() == b"cache-control" for key, _ in response_headers):
                    response_headers.append((b"cache-control", b"no-store"))
                message["headers"] = response_headers
            await send(message)

        try:
            await self.app(scope, limited_receive, secure_send)
        except _RequestTooLarge:
            await self._error(scope, receive, send, 413, "REQUEST_TOO_LARGE",
                              limit_message)

    @staticmethod
    def _requires_auth(path: str) -> bool:
        if path.startswith("/api/"):
            return path not in {"/api/auth/login", "/api/auth/session"}
        return path in {"/docs", "/openapi.json", "/redoc"} or path.startswith("/docs/")

    @staticmethod
    def _cookie(header: bytes | None) -> str | None:
        if not header:
            return None
        cookie = SimpleCookie()
        try:
            cookie.load(header.decode("latin-1"))
        except CookieError:
            return None
        morsel = cookie.get(SESSION_COOKIE)
        return None if morsel is None else morsel.value

    @staticmethod
    async def _error(scope: dict[str, Any], receive: Any, send: Any, status_code: int,
                     code: str, message: str, headers: dict[str, str] | None = None) -> None:
        response_headers = {"Cache-Control": "no-store"}
        if headers:
            response_headers.update(headers)
        response = JSONResponse({"error": {"code": code, "message": message}},
                                status_code=status_code, headers=response_headers)
        await response(scope, receive, send)


class _RequestTooLarge(Exception):
    pass
