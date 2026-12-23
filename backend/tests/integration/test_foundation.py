import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import get_settings, Settings
from app.core.errors import AppError, ContractValidationError, ERROR_STATUS
from app.core.validation import validate_analysis, validate_brief, validate_project
from app.main import create_app
from app.schemas.models import (
    AnalyzeRequest, AnalysisResult, BriefResult, ErrorResponse, ProjectResult, SECTION_ORDER,
)

CONTRACTS = Path(__file__).resolve().parents[3] / "contracts"

def fixture(name):
    return json.loads((CONTRACTS / "fixtures" / f"{name}.json").read_text())

@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL"):
        monkeypatch.setenv(name, "")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()

@pytest.mark.parametrize("name,model", [
    ("analyze-request", AnalyzeRequest), ("analysis-result", AnalysisResult),
    ("brief-result", BriefResult), ("project-result", ProjectResult),
    ("error-response", ErrorResponse), ("analysis-exclusions", AnalysisResult),
    ("analysis-conflicting-pages", AnalysisResult), ("analysis-complete", AnalysisResult),
])
def test_valid_fixture(name, model):
    assert model.model_validate(fixture(name)).model_dump(mode="json") == fixture(name)

def test_core_fixture_integrity():
    req = AnalyzeRequest.model_validate(fixture("analyze-request"))
    analysis = AnalysisResult.model_validate(fixture("analysis-result"))
    brief = BriefResult.model_validate(fixture("brief-result"))
    result = ProjectResult.model_validate(fixture("project-result"))
    validate_analysis(analysis, req.request_text)
    validate_brief(analysis, brief)
    validate_project(result, req.request_text)
    assert result.model_dump() == {**analysis.model_dump(), **brief.model_dump()}
    assert [section.key for section in brief.brief.sections] == list(SECTION_ORDER)
    assert [len(analysis.requirements.confirmed), len(analysis.requirements.unclear), len(analysis.requirements.missing)] == [3, 2, 6]

@pytest.mark.parametrize("payload", [{"request_text": ""}, {"request_text": " \n\t"}, {"request_text": "a"*10001}, {"request_text": 123}, {"request_text": "ok", "unexpected": True}, {}])
def test_invalid_inputs(payload):
    with pytest.raises(ValidationError):
        AnalyzeRequest.model_validate(payload)
    response = TestClient(create_app()).post("/api/v1/analyze", json=payload)
    assert response.status_code == 422
    assert response.json() == fixture("error-response")

def test_preserve_input():
    text = "  Exact\r\nInput  "
    assert AnalyzeRequest(request_text=text).request_text == text
    analysis = AnalysisResult.model_validate(fixture("analysis-result"))
    with pytest.raises(ContractValidationError):
        validate_analysis(analysis, analysis.original_request + " ")

def test_invalid_evidence_fixture():
    with pytest.raises(ValidationError):
        AnalysisResult.model_validate(fixture("analysis-invalid-evidence"))

@pytest.mark.parametrize("mutation", ["duplicate_req", "missing_evidence", "no_evidence", "unclear_brief", "missing_deliverable", "confirmed_question", "duplicate_del", "duplicate_question", "wrong_order", "duplicate_reference", "unknown_reference", "nonactionable_deliverable"])
def test_negative_project_integrity(mutation):
    data = fixture("project-result")
    groups = data["requirements"]
    if mutation == "duplicate_req":
        groups["missing"][0]["id"] = groups["confirmed"][0]["id"]
    elif mutation == "missing_evidence":
        groups["missing"][0]["evidence"] = "ASAP"
    elif mutation == "no_evidence":
        groups["unclear"][0]["evidence"] = None
    elif mutation == "unclear_brief":
        data["brief"]["sections"][1]["items"][0]["requirement_ids"] = ["REQ-004"]
    elif mutation == "missing_deliverable":
        data["deliverables"][0]["requirement_ids"] = ["REQ-006"]
    elif mutation == "confirmed_question":
        data["questions"][0]["requirement_ids"] = ["REQ-001"]
    elif mutation == "duplicate_del":
        data["deliverables"][1]["id"] = data["deliverables"][0]["id"]
    elif mutation == "duplicate_question":
        data["questions"][1]["id"] = data["questions"][0]["id"]
    elif mutation == "wrong_order":
        data["brief"]["sections"].reverse()
    elif mutation == "duplicate_reference":
        data["deliverables"][0]["requirement_ids"] = ["REQ-001", "REQ-001"]
    elif mutation == "unknown_reference":
        data["questions"][0]["requirement_ids"] = ["REQ-999"]
    elif mutation == "nonactionable_deliverable":
        groups["confirmed"][0]["kind"] = "exclusion"
    with pytest.raises(ValidationError):
        ProjectResult.model_validate(data)

def test_unconfigured_api():
    client = TestClient(create_app())
    assert client.get("/health").json() == {"status": "ok"}
    for response in [client.get("/ready"), client.post("/api/v1/analyze", json=fixture("analyze-request"))]:
        assert response.status_code == 503
        assert response.json() == AppError("PROVIDER_NOT_CONFIGURED").response().model_dump()

def test_configured_foundation_never_mocks(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "https://example.invalid/v1/")
    monkeypatch.setenv("LLM_API_KEY", "test-only")
    monkeypatch.setenv("LLM_MODEL", "test-only")
    def absent(name):
        raise ModuleNotFoundError(name=name)

    monkeypatch.setattr("app.orchestrator.pipeline.import_module", absent)
    assert get_settings().provider_configured
    assert get_settings().llm_base_url == "https://example.invalid/v1"
    client = TestClient(create_app())
    for response in [client.get("/ready"), client.post("/api/v1/analyze", json=fixture("analyze-request"))]:
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "PROVIDER_UNAVAILABLE"
        assert "test-only" not in response.text

def test_openapi_frozen():
    schema = create_app().openapi()
    assert schema == json.loads((CONTRACTS / "openapi.yaml").read_text())
    components = schema["components"]["schemas"]
    assert {"AnalysisResult", "BriefResult", "ProjectResult", "AnalyzeRequest", "ErrorResponse"} <= components.keys()
    assert set(schema["paths"]["/api/v1/analyze"]["post"]["responses"]) == {"200", "422", "503", "504", "502", "500"}
    def check_refs(value):
        if isinstance(value, dict):
            if "$ref" in value:
                target = value["$ref"].split("/")[-1]
                assert target in components
            for child in value.values():
                check_refs(child)
        elif isinstance(value, list):
            for child in value:
                check_refs(child)
    check_refs(schema)

@pytest.mark.parametrize("code,status", list(ERROR_STATUS.items()))
def test_error_mapping(code, status):
    error = AppError(code)
    assert error.status_code == status
    assert error.response().error.code == code

def test_settings_rejects_credentials_in_url():
    with pytest.raises(ValidationError):
        Settings(llm_base_url="https://user:secret@example.invalid/v1")
