# BriefReady AI contract v1.0.0 (frozen)

The authoritative wire contract is [openapi.yaml](openapi.yaml) (JSON syntax, valid YAML 1.2/OpenAPI 3.1). Python types live in `backend/app/schemas/models.py`; examples in `fixtures/`. No other envelope or classification field is allowed. All keys are required, unknown fields rejected, strings are not normalized. All arrays may be empty except references and the 14 canonical sections.

## Data model

| Type | Fields |
| --- | --- |
| AnalyzeRequest | request_text: nonblank string, max 10000 characters |
| Requirement | id, category, kind, text, evidence (string or null), reason |
| RequirementGroups | confirmed, unclear, missing: Requirement[] |
| AnalysisResult | original_request (exact request), requirements: RequirementGroups |
| BriefItem | text, requirement_ids: nonempty string[] |
| BriefSection | key, label, items: BriefItem[] |
| ProjectBrief | title, sections: BriefSection[] |
| Deliverable | id, text, requirement_ids: nonempty string[] |
| ClarificationQuestion | id, text, priority, requirement_ids: nonempty string[] |
| BriefResult | brief: ProjectBrief, deliverables: Deliverable[], questions: ClarificationQuestion[] |
| ProjectResult | original_request, requirements, brief, deliverables, questions |
| ErrorResponse | error: {code, message, retryable (boolean)} |

Category: scope, objective, functionality, design, technical, content, responsibility, timeline, budget, constraint, acceptance, deployment, other.

Kind: deliverable, constraint, exclusion, decision, context.

Priority: high, medium, low.

All 14 section keys occur exactly once in this order: objective, scope, features, design, technical, content, responsibilities, constraints, exclusions, timeline, budget, deployment, acceptance, other. Use `SECTION_ORDER` and `SECTION_LABELS` from models. Empty items = no supported information; display "To be confirmed", not an invented BriefItem. Neutral title "Project Brief" is safe.

## Integrity

- Preserve source request exactly, including whitespace, casing and punctuation. IDs unique across requirement groups; use stable REQ-001, DEL-001, Q-001 patterns for deterministic outputs.
- Confirmed and unclear evidence must be an exact, nonblank substring; missing evidence is null. Evidence is necessary but not sufficient: check semantic entailment, qualifiers, negations, quantities, responsibilities, exclusions and contradictions. Split contradictory statements into separate unclear items or use a span containing the contradiction. Lack of evidence can never confirm a commitment.
- Each factual brief item references confirmed requirement IDs only. Only confirmed requirements of kind deliverable may enter the checklist. Exclusions, constraints, decisions and context are not deliverables. Questions reference only unclear or missing IDs. Reference arrays have unique IDs; deliverable and question IDs are unique within their respective arrays.
- An empty section stays empty. The generator must not invent facts, even when a valid reference exists. Structural validation cannot establish semantic truth.

## Engine interface (run Python from backend/)

```python
from app.schemas.models import AnalysisResult, BriefResult, ProjectResult
from app.engines.requirements.engine import analyze_requirements
from app.engines.brief.engine import generate_brief

async def analyze_requirements(request_text: str) -> AnalysisResult: ...
def generate_brief(analysis: AnalysisResult) -> BriefResult: ...
```

Shared import paths and signatures:

```python
from app.core.validation import (
    validate_analysis, validate_brief_ids, validate_brief, validate_project
)
from app.core.errors import AppError, ProviderError, ContractValidationError
from app.core.config import Settings, get_settings

def validate_analysis(analysis: AnalysisResult, request_text: str | None = None) -> None: ...
def validate_brief_ids(result: BriefResult) -> None: ...
def validate_brief(analysis: AnalysisResult, result: BriefResult) -> None: ...
def validate_project(result: ProjectResult, request_text: str) -> None: ...
def get_settings() -> Settings: ...
```

Validators raise ContractValidationError (ValueError subclass); Pydantic wraps these as ValidationError during model construction. After receiving model output, Member 2 validates against the original argument. Member 3 validates the result against its input analysis. Member 1 validates combined ProjectResult against the actual request; translate invalid model output to AppError("INVALID_MODEL_OUTPUT"). ProviderError(code: ErrorCode) and AppError(code: ErrorCode) expose status_code and response() -> ErrorResponse. Never include raw payloads or credentials in errors. Engine implementations ship separately. The orchestrator resolves their canonical exports at runtime.

## REST interface

POST /api/v1/analyze: AnalyzeRequest JSON -> HTTP 200 ProjectResult.
GET /health -> 200 {"status":"ok"} (liveness).
GET /ready -> 200 {"status":"ready"} only when configured and operational; otherwise 503 ErrorResponse.

| HTTP | Error code | Retryable |
| --- | --- | --- |
| 422 | INVALID_INPUT | false |
| 503 | PROVIDER_NOT_CONFIGURED | false |
| 504 | PROVIDER_TIMEOUT | true |
| 503 | PROVIDER_UNAVAILABLE | true |
| 502 | INVALID_MODEL_OUTPUT | true |
| 500 | INTERNAL_ERROR | false |

Readiness checks local configuration and engine availability only. With configuration but absent engines, readiness and valid analysis requests return 503 PROVIDER_UNAVAILABLE. See the [integration guide](../README.md) for verification steps.

## Configuration

Root .env is read by Settings; process environment overrides it. `get_settings()` caches configuration per process; restart after changes. LLM_BASE_URL is the API root (including /v1 when needed); append /chat/completions. LLM_API_KEY is backend-only (SecretStr; explicitly unwrap only for the provider authorization header). LLM_MODEL required; LLM_TIMEOUT_SECONDS defaults to 30; CORS_ORIGINS comma-separated exact frontend origins. VITE_API_BASE_URL belongs in frontend/.env.local: backend origin, no /api/v1 suffix.

## Fixtures

Core fixture set: analyze-request, analysis-result, brief-result, project-result, error-response. Additional analysis-exclusions, analysis-conflicting-pages, analysis-complete and analysis-invalid-evidence; the last is deliberately invalid and must fail validation. Fixtures are tests, never production fallbacks.
