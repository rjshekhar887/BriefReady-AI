"""Lightweight request guards for public MVP deployment.

Note: In-memory rate limiting and concurrency guards protect a single backend
worker process. Multi-instance deployments should also enforce rate limits and
request-body limits at the reverse proxy, CDN, or hosting edge.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from time import monotonic

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import AppError

_MAX_TRACKED_CLIENTS = 4096


class SlidingWindowRateLimiter:
    """Bounded in-memory per-key sliding window limiter."""

    def __init__(self, max_requests: int, window_seconds: int):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = {}

    def allow(self, key: str) -> tuple[bool, int]:
        if self.max_requests <= 0:
            return True, 0
        now = monotonic()
        cutoff = now - self.window_seconds
        bucket = self._hits.get(key)
        if bucket is not None:
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if not bucket:
                self._hits.pop(key, None)
                bucket = None
        if bucket is not None and len(bucket) >= self.max_requests:
            retry_after = max(1, int(bucket[0] + self.window_seconds - now) + 1)
            return False, retry_after
        if bucket is None:
            if len(self._hits) >= _MAX_TRACKED_CLIENTS:
                self._prune(cutoff)
            bucket = deque()
            self._hits[key] = bucket
        bucket.append(now)
        return True, 0

    def _prune(self, cutoff: float) -> None:
        expired = [k for k, q in self._hits.items() if not q or q[-1] <= cutoff]
        for k in expired:
            self._hits.pop(k, None)
        while len(self._hits) >= _MAX_TRACKED_CLIENTS:
            oldest_key = next(iter(self._hits))
            self._hits.pop(oldest_key, None)


def _body_too_large_response() -> JSONResponse:
    error = AppError("INVALID_INPUT")
    return JSONResponse(
        status_code=error.status_code,
        content=error.response().model_dump(mode="json"),
    )


class BodySizeLimitMiddleware:
    """Reject oversized analysis and regeneration payloads before JSON parsing."""

    def __init__(self, app: ASGIApp, max_bytes: int, path: str = "/api/v1/analyze"):
        self.app = app
        self.max_bytes = max_bytes
        self.path = path

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope.get("method") != "POST" or scope.get("path") not in (self.path, "/api/v2/analyze", "/api/v2/regenerate"):
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        content_length = headers.get("content-length")
        if content_length is not None:
            try:
                if int(content_length) > self.max_bytes:
                    response = _body_too_large_response()
                    await response(scope, receive, send)
                    return
            except ValueError:
                pass

        chunks: list[bytes] = []
        total = 0
        more_body = True
        while more_body:
            message: Message = await receive()
            if message["type"] == "http.disconnect":
                return
            body = message.get("body", b"")
            total += len(body)
            if total > self.max_bytes:
                response = _body_too_large_response()
                await response(scope, receive, send)
                return
            chunks.append(body)
            more_body = message.get("more_body", False)

        full_body = b"".join(chunks)
        replayed = False

        async def replay_receive() -> Message:
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": full_body, "more_body": False}
            return await receive()

        await self.app(scope, replay_receive, send)


class SecurityHeadersMiddleware:
    """Attach baseline non-intrusive security headers to HTTP responses."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                raw_headers = list(message.get("headers", []))
                existing = {name.lower() for name, _ in raw_headers}
                defaults: list[tuple[bytes, bytes]] = [
                    (b"x-content-type-options", b"nosniff"),
                    (b"x-frame-options", b"DENY"),
                    (b"referrer-policy", b"no-referrer"),
                ]
                for name, value in defaults:
                    if name not in existing:
                        raw_headers.append((name, value))
                message = {**message, "headers": raw_headers}
            await send(message)

        await self.app(scope, receive, send_with_headers)


def client_identifier(scope_client: tuple[str, int] | None, _: Callable | None = None) -> str:
    """Return direct peer host without trusting spoofable forwarding headers."""
    if scope_client and scope_client[0]:
        return scope_client[0]
    return "unknown"

