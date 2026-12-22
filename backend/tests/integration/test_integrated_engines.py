"""Exercise the assembled API and both real engines against a local fixture provider."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.validation import validate_project
from app.main import create_app
from app.schemas.models import ProjectResult

FIXTURES = Path(__file__).resolve().parents[3] / "contracts" / "fixtures"
ORIGIN = "http://localhost:5173"


@pytest.mark.parametrize(
    "fixture_name",
    ["analysis-result", "analysis-conflicting-pages", "analysis-exclusions", "analysis-complete"],
)
def test_integrated_engines_over_http(monkeypatch, fixture_name):
    fixture = json.loads((FIXTURES / f"{fixture_name}.json").read_text(encoding="utf-8"))
    calls = []

    class FixtureProvider(BaseHTTPRequestHandler):
        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            calls.append((self.path, self.headers.get("Authorization"), payload))
            content = json.dumps({"choices": [{"message": {"content":
                json.dumps(fixture["requirements"])}}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), FixtureProvider)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    monkeypatch.setenv("LLM_BASE_URL", f"http://127.0.0.1:{server.server_port}/v1")
    monkeypatch.setenv("LLM_API_KEY", "fixture-only-key")
    monkeypatch.setenv("LLM_MODEL", "fixture-model")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "10")
    monkeypatch.setenv("CORS_ORIGINS", ORIGIN)
    # This test must never route synthetic provider traffic through a host proxy.
    for proxy in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        monkeypatch.delenv(proxy, raising=False)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    get_settings.cache_clear()
    try:
        with TestClient(create_app()) as client:
            assert client.get("/health").status_code == 200
            assert client.get("/ready").status_code == 200
            assert not calls
            response = client.options("/api/v1/analyze", headers={
                "Origin": ORIGIN,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            })
            assert response.status_code == 200
            assert response.headers["access-control-allow-origin"] == ORIGIN
            response = client.post("/api/v1/analyze", json={"request_text": fixture["original_request"]},
                                   headers={"Origin": ORIGIN})
            assert response.status_code == 200, response.text
            assert response.headers["access-control-allow-origin"] == ORIGIN
            result = ProjectResult.model_validate(response.json())
            validate_project(result, fixture["original_request"])
            assert result.requirements.model_dump() == fixture["requirements"]
            confirmed = {item.id for item in result.requirements.confirmed if item.kind == "deliverable"}
            assert {rid for item in result.deliverables for rid in item.requirement_ids} == confirmed
            assert client.post("/api/v1/analyze", json={"request_text": " "}).status_code == 422
            assert len(calls) == 1
            path, authorization, payload = calls[0]
            assert path == "/v1/chat/completions"
            assert authorization == "Bearer fixture-only-key"
            assert payload["model"] == "fixture-model"
            assert fixture["original_request"] in payload["messages"][1]["content"]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
        get_settings.cache_clear()
