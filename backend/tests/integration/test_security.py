"""Regression tests for body-size limits, rate limiting, concurrency, and headers."""

import asyncio
import json
import sys
from pathlib import Path
from types import ModuleType
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app
from app.schemas.models import AnalysisResult, BriefResult, ErrorResponse

URL = "/api/v1/analyze"
REQ = "app.engines.requirements.engine"
BRIEF = "app.engines.brief.engine"


def _fixture(name: str) -> dict:
    path = Path(__file__).resolve().parents[3] / "contracts" / "fixtures"
    return json.loads((path / f"{name}.json").read_text(encoding="utf-8"))


@pytest.fixture
def configured_engines(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "https://provider.invalid/v1")
    monkeypatch.setenv("LLM_API_KEY", "test-only-key")
    monkeypatch.setenv("LLM_MODEL", "test-model")
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:5173")
    monkeypatch.setenv("RATE_LIMIT_REQUESTS", "2")
    monkeypatch.setenv("RATE_LIMIT_WINDOW_SECONDS", "60")
    monkeypatch.setenv("MAX_CONCURRENT_ANALYSES", "1")
    monkeypatch.setenv("MAX_REQUEST_BODY_BYTES", "16384")
    get_settings.cache_clear()

    requirements = ModuleType(REQ)
    brief = ModuleType(BRIEF)
    requirements.analyze_requirements = AsyncMock(
        return_value=AnalysisResult.model_validate(_fixture("analysis-result"))
    )
    brief.generate_brief = Mock(
        return_value=BriefResult.model_validate(_fixture("brief-result"))
    )
    monkeypatch.setitem(sys.modules, REQ, requirements)
    monkeypatch.setitem(sys.modules, BRIEF, brief)
    yield requirements.analyze_requirements
    get_settings.cache_clear()


def test_security_headers_present(configured_engines):
    with TestClient(create_app()) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"


def test_oversized_body_rejected_before_parsing(configured_engines):
    oversized = json.dumps({"request_text": "x" * 20_000}).encode("utf-8")
    with TestClient(create_app()) as client:
        response = client.post(
            URL,
            content=oversized,
            headers={
                "Content-Type": "application/json",
                "Origin": "http://localhost:5173",
            },
        )
    assert response.status_code == 422
    detail = ErrorResponse.model_validate(response.json()).error
    assert detail.code == "INVALID_INPUT"
    assert detail.retryable is False
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    configured_engines.assert_not_awaited()


def test_rate_limit_returns_canonical_503_with_retry_after(configured_engines):
    payload = _fixture("analyze-request")
    with TestClient(create_app()) as client:
        assert client.post(URL, json=payload).status_code == 200
        assert client.post(URL, json=payload).status_code == 200
        blocked = client.post(URL, json=payload, headers={"Origin": "http://localhost:5173"})
    assert blocked.status_code == 503
    detail = ErrorResponse.model_validate(blocked.json()).error
    assert detail.code == "PROVIDER_UNAVAILABLE"
    assert detail.retryable is True
    assert int(blocked.headers["retry-after"]) >= 1
    assert blocked.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert configured_engines.await_count == 2


def test_concurrency_limit_returns_503(configured_engines):
    app = create_app()
    payload = _fixture("analyze-request")

    async def run():
        await app.state.analysis_semaphore.acquire()
        try:
            with TestClient(app) as client:
                return client.post(URL, json=payload)
        finally:
            app.state.analysis_semaphore.release()

    response = asyncio.run(run())
    assert response.status_code == 503
    detail = ErrorResponse.model_validate(response.json()).error
    assert detail.code == "PROVIDER_UNAVAILABLE"
    assert detail.retryable is True
    assert response.headers["retry-after"] == "5"
    configured_engines.assert_not_awaited()

