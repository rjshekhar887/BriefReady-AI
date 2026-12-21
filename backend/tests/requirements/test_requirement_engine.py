import httpx
import pytest
import os
from pydantic import SecretStr

from app.core.config import Settings, get_settings
from app.core.errors import AppError, ProviderError
from app.engines.requirements.engine import _analyze_with_provider
from app.engines.requirements.provider import OpenAICompatibleProvider
from app.schemas.models import AnalysisResult


class FakeProvider:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.calls = 0

    async def extract_json(self, system_prompt, user_prompt):
        self.calls += 1
        response = next(self.responses)
        if isinstance(response, Exception):
            raise response
        return response


def extraction(confirmed=None, unclear=None, missing=None):
    return {
        "confirmed": confirmed or [],
        "unclear": unclear or [],
        "missing": missing or [],
    }


@pytest.mark.asyncio
async def test_vague_request_and_missing_decisions():
    request = "Build a modern e-commerce website with a payment system. Complete it ASAP."
    provider = FakeProvider([extraction(
        confirmed=[{
            "category": "scope", "kind": "deliverable",
            "text": "Build an e-commerce website",
            "evidence": "e-commerce website", "reason": "Explicit request.",
        }],
        unclear=[
            {"category": "design", "kind": "decision", "text": "Define the modern visual style",
             "evidence": "modern", "reason": "Subjective style."},
            {"category": "timeline", "kind": "decision", "text": "Specify an exact delivery deadline",
             "evidence": "ASAP", "reason": "No concrete deadline."},
        ],
        missing=[{
            "category": "budget", "kind": "decision",
            "text": "Confirm project budget", "evidence": None,
            "reason": "Budget is absent.",
        }],
    )])

    result = await _analyze_with_provider(request, provider)

    assert result.original_request == request
    assert len(result.requirements.confirmed) == 1
    assert len(result.requirements.unclear) == 2
    assert len(result.requirements.missing) == 1
    assert result.requirements.missing[0].evidence is None
    ids = [item.id for group in (
        result.requirements.confirmed,
        result.requirements.unclear,
        result.requirements.missing,
    ) for item in group]
    assert len(ids) == len(set(ids))


@pytest.mark.asyncio
async def test_contradictory_page_counts_remain_unclear():
    request = "Build a website with 5 pages. The website must have 8 pages."
    provider = FakeProvider([extraction(
        confirmed=[{
            "category": "scope", "kind": "deliverable", "text": "Build a website",
            "evidence": "Build a website", "reason": "Explicit request.",
        }],
        unclear=[{
            "category": "scope", "kind": "decision",
            "text": "Resolve conflicting page counts: 5 versus 8",
            "evidence": "5 pages. The website must have 8 pages",
            "reason": "The page count conflicts.",
        }],
    )])

    result = await _analyze_with_provider(request, provider)
    assert len(result.requirements.confirmed) == 1
    assert len(result.requirements.unclear) == 1


@pytest.mark.asyncio
async def test_no_login_exclusion_and_complete_request():
    request = "Create five pages. No login is needed."
    provider = FakeProvider([extraction(
        confirmed=[
            {"category": "scope", "kind": "deliverable", "text": "Create five pages",
             "evidence": "five pages", "reason": "Explicit page count."},
            {"category": "constraint", "kind": "exclusion", "text": "No login",
             "evidence": "No login", "reason": "Explicit exclusion."},
        ],
    )])
    result = await _analyze_with_provider(request, provider)
    assert result.requirements.confirmed[1].kind == "exclusion"
    assert "5" not in result.requirements.confirmed[0].text


@pytest.mark.asyncio
async def test_invalid_evidence_triggers_one_bounded_repair():
    request = "Build a portfolio website."
    invalid = extraction(confirmed=[{
        "category": "scope", "kind": "deliverable", "text": "Build a portfolio website",
        "evidence": "made-up source", "reason": "Unsupported.",
    }])
    valid = extraction(confirmed=[{
        "category": "scope", "kind": "deliverable", "text": "Build a portfolio website",
        "evidence": "portfolio website", "reason": "Explicit request.",
    }])
    provider = FakeProvider([invalid, valid])

    result = await _analyze_with_provider(request, provider)
    assert provider.calls == 2
    assert result.requirements.confirmed[0].evidence == "portfolio website"


@pytest.mark.asyncio
async def test_repair_limit_returns_invalid_model_output():
    request = "Build a website."
    provider = FakeProvider([
        extraction(confirmed=[{
            "category": "scope", "kind": "deliverable", "text": "Build a website",
            "evidence": "invented evidence", "reason": "Unsupported.",
        }]),
        extraction(confirmed=[{
            "category": "scope", "kind": "deliverable", "text": "Build a website",
            "evidence": "other invented evidence", "reason": "Unsupported.",
        }]),
    ])
    with pytest.raises(AppError) as exc:
        await _analyze_with_provider(request, provider)
    assert exc.value.code == "INVALID_MODEL_OUTPUT"
    assert provider.calls == 2


@pytest.mark.asyncio
async def test_malformed_and_unknown_fields_are_rejected():
    request = "Build a website."
    malformed = {"confirmed": "not-an-array", "unclear": [], "missing": []}
    provider = FakeProvider([malformed, {"confirmed": [], "unclear": [], "missing": [],
        "unexpected": True}])
    with pytest.raises(AppError) as exc:
        await _analyze_with_provider(request, provider)
    assert exc.value.code == "INVALID_MODEL_OUTPUT"


@pytest.mark.asyncio
async def test_duplicate_items_are_removed_but_conflicts_remain():
    request = "Build 5 pages. Build 5 pages. Build 8 pages."
    provider = FakeProvider([extraction(
        confirmed=[{
            "category": "scope", "kind": "deliverable", "text": "Build five pages",
            "evidence": "5 pages", "reason": "Explicit."
        }, {
            "category": "scope", "kind": "deliverable", "text": "Build five pages",
            "evidence": "5 pages", "reason": "Explicit.",
        }],
        unclear=[{
            "category": "scope", "kind": "decision", "text": "Resolve 5 or 8 pages",
            "evidence": "Build 5 pages. Build 5 pages. Build 8 pages.",
            "reason": "Conflicting counts.",
        }],
    )])
    result = await _analyze_with_provider(request, provider)
    assert len(result.requirements.confirmed) == 1
    assert len(result.requirements.unclear) == 1


@pytest.mark.asyncio
async def test_missing_evidence_must_be_null():
    request = "Build a website."
    invalid = extraction(missing=[{
        "category": "budget", "kind": "decision", "text": "Confirm budget",
        "evidence": "Build", "reason": "Budget absent.",
    }])
    valid = extraction(missing=[{
        "category": "budget", "kind": "decision", "text": "Confirm budget",
        "evidence": None, "reason": "Budget absent.",
    }])
    provider = FakeProvider([invalid, valid])
    result = await _analyze_with_provider(request, provider)
    assert result.requirements.missing[0].evidence is None


def test_provider_configuration_and_http_errors():
    settings = Settings(
        llm_base_url="https://example.com/v1",
        llm_api_key=SecretStr("test-key"),
        llm_model="test-model",
    )
    transport = httpx.MockTransport(lambda request: httpx.Response(
        429, request=request,
    ))

    async def run():
        async with httpx.AsyncClient(transport=transport) as client:
            provider = OpenAICompatibleProvider(settings, client)
            with pytest.raises(AppError) as exc:
                await provider.extract_json("system", "user")
            assert exc.value.code == "PROVIDER_UNAVAILABLE"

    import asyncio
    asyncio.run(run())


@pytest.mark.asyncio
async def test_transient_provider_failure_is_retried_once():
    request = "Build a website."
    provider = FakeProvider([
        ProviderError("PROVIDER_UNAVAILABLE"),
        extraction(confirmed=[{
            "category": "scope", "kind": "deliverable", "text": "Build a website",
            "evidence": "Build a website", "reason": "Explicit request.",
        }]),
    ])
    result = await _analyze_with_provider(request, provider)
    assert provider.calls == 2
    assert len(result.requirements.confirmed) == 1


@pytest.mark.skipif(
    not (os.getenv("LLM_BASE_URL") and os.getenv("LLM_API_KEY") and os.getenv("LLM_MODEL")),
    reason="Real provider configuration is not present",
)
@pytest.mark.asyncio
async def test_genuine_provider_smoke():
    from app.engines.requirements.engine import analyze_requirements

    get_settings.cache_clear()
    result = await analyze_requirements("Create a one-page portfolio. No login.")
    assert isinstance(result, AnalysisResult)
    assert result.original_request == "Create a one-page portfolio. No login."
