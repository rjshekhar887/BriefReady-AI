"""Per-request counters without request text, model output or credentials."""

import logging
import secrets
from contextvars import ContextVar
from dataclasses import dataclass, field
from time import monotonic

from starlette.datastructures import MutableHeaders
from starlette.requests import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send


@dataclass
class AnalysisTrace:
    request: Request | None = None
    calls: int = 0
    events: list[str] = field(default_factory=list)
    request_id: str = field(default_factory=lambda: secrets.token_hex(12))


_current: ContextVar[AnalysisTrace | None] = ContextVar("analysis_trace", default=None)


def trace_id() -> str:
    trace = _current.get()
    return trace.request_id if trace else "-"


async def disconnected() -> bool:
    # The request body has already been consumed before the provider runs.
    trace = _current.get()
    return bool(trace and trace.request and await trace.request.is_disconnected())


def count_call() -> None:
    if trace := _current.get():
        trace.calls += 1


def record(category: str) -> None:
    if trace := _current.get():
        if category not in trace.events:
            trace.events.append(category)


class AnalysisDiagnostics:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope.get("method") != "POST" or scope["path"] not in (
            "/api/v1/analyze",
            "/api/v2/analyze",
        ):
            await self.app(scope, receive, send)
            return

        start = monotonic()
        trace = AnalysisTrace(request=Request(scope, receive))
        token = _current.set(trace)

        async def respond(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = trace.request_id
                headers["X-Analysis-Calls"] = str(trace.calls)
                events = ",".join(trace.events) or "none"
                headers["X-Analysis-Events"] = events
                logging.getLogger("uvicorn.error").info(
                    "analysis request_id=%s status=%d calls=%d events=%s elapsed_ms=%d",
                    trace.request_id,
                    message["status"],
                    trace.calls,
                    events,
                    (monotonic() - start) * 1000,
                )
            await send(message)

        try:
            await self.app(scope, receive, respond)
        finally:
            _current.reset(token)
