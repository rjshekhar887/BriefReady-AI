"""Regression cases derived from real production failures, without provider credentials."""

import json
from pathlib import Path

import httpx
import pytest
from pydantic import SecretStr

from app.core.config import Settings
from app.core.errors import AppError, ContractValidationError
from app.core.validation import validate_analysis, validate_project
from app.engines.requirements.engine import _analyze_with_provider
from app.engines.requirements.normalization import normalize_extraction
from app.engines.requirements.provider import OpenAICompatibleProvider
from app.schemas.models import ProjectResult

LMS = json.loads((Path(__file__).parent / "fixtures/lms.json").read_text(encoding="utf-8"))["request_text"]
HOTEL = (Path(__file__).parent / 'fixtures/hotel-production.txt').read_text(encoding="utf-8").rstrip('\n')
sections = LMS.split("\n\n")


def item(text, evidence=None, kind="deliverable"):
    return dict(
        category="functionality",
        kind=kind,
        text=text,
        evidence=evidence or text,
        reason="From request",
    )


def extraction():
    return dict(
        confirmed=[
            item("online examinations"),
            item("₹2,50,000", sections[5], "constraint"),
            item(sections[11], kind="exclusion"),
        ],
        unclear=[
            item("attendance tracking", sections[9], "decision"),
            item(sections[8]),
            item("Hindi language support", sections[6]),
            item("examination duration", sections[7]),
        ],
        missing=[],
    )


def hotel_extraction():
    paragraphs = HOTEL.split('\n\n')
    confirmed = [item(p, kind='constraint') for i, p in enumerate(paragraphs)
                 if i not in {4, 6, 7, 10}]
    budget, timeline = paragraphs[4].split(' The initial', 1)
    confirmed.append(item(budget, kind='constraint'))
    confirmed.append(item(paragraphs[7], kind='exclusion'))
    return dict(confirmed=confirmed, unclear=[
        item('Conflict — The initial' + timeline, 'The initial' + timeline, 'decision'),
        item(paragraphs[6], kind='decision'),
        item(paragraphs[10], kind='decision'),
    ], missing=[])


def test_hotel_complete_quotes_preserve_material_source():
    result = normalize_extraction(hotel_extraction(), HOTEL)
    validate_analysis(result, HOTEL)
    requirements = result.requirements.confirmed + result.requirements.unclear
    assert all(r.evidence in HOTEL for r in requirements)
    assert all(any(sentence in r.evidence for r in requirements)
               for paragraph in HOTEL.split('\n\n')
               for sentence in paragraph.split('. ') if sentence)
    exclusions = [r for r in result.requirements.confirmed if r.kind == 'exclusion']
    assert len(exclusions) == 1
    assert all(x in exclusions[0].evidence for x in (
        'online payment processing', 'native mobile applications', 'live chat', 'loyalty reward programs'))
    assert any('April 30' in r.evidence and 'April 15' in r.evidence
               for r in result.requirements.unclear)


def test_exact_lms_repeated_feature_and_unrelated_channel():
    assert len(LMS) == 1353
    result = normalize_extraction(extraction(), LMS)
    groups = result.requirements
    assert groups.confirmed[0].text == "online examinations"
    assert groups.confirmed[1].text == "₹2,50,000"
    assert groups.confirmed[2].kind == "exclusion"
    assert len(groups.unclear) == 4
    assert groups.unclear[0].text == "Conflict — attendance tracking"
    assert groups.unclear[0].evidence == sections[9]
    groups.unclear[0].id = groups.confirmed[0].id
    with pytest.raises(ContractValidationError, match="Duplicate"):
        validate_analysis(result, LMS)


@pytest.mark.parametrize("text", ["attendance tracking", "Conflict — attendance tracking"])
def test_one_sided_quote_is_not_repaired(text):
    raw = extraction()
    raw["unclear"][0] = item(text, "Student attendance tracking is mandatory.")
    with pytest.raises(ContractValidationError):
        normalize_extraction(raw, LMS)


@pytest.mark.parametrize(
    "feature",
    [
        "attendance tracking",
        "online fee payments",
        "AI-powered personalized learning recommendations",
    ],
)
def test_cannot_promote_excluded_or_uncertain_features(feature):
    raw = extraction()
    raw["confirmed"].append(item(feature))
    with pytest.raises(ContractValidationError):
        normalize_extraction(raw, LMS)


def test_online_channel_exception_does_not_hide_a_payment_conflict():
    source = "Include online payments. Do not include online fee payments."
    with pytest.raises(ContractValidationError):
        normalize_extraction(
            dict(confirmed=[item("online payments")], unclear=[], missing=[]), source
        )


def test_invalid_reference_rejected():
    path = Path(__file__).resolve().parents[3] / "contracts/fixtures/project-result.json"
    result = ProjectResult.model_validate_json(path.read_text(encoding="utf-8"))
    result.deliverables[0].requirement_ids = ["REQ-999"]
    with pytest.raises(ContractValidationError, match="references"):
        validate_project(result, result.original_request)


async def run(responses, calls):
    def handle(request):
        calls.append(json.loads(request.content))
        answer = next(responses)
        if isinstance(answer, int):
            return httpx.Response(answer, json={"error": "redacted"})
        if answer == "timeout":
            raise httpx.ReadTimeout("timeout")
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {"content": answer},
                        "finish_reason": "length" if answer == "cut" else "stop",
                    }
                ]
            },
        )

    settings = Settings(
        llm_base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        llm_model="gemini-test",
        llm_api_key=SecretStr("test"),
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        return await _analyze_with_provider(
            LMS, OpenAICompatibleProvider(settings, client), timeout_seconds=30
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("problem", ["cut", "{", "timeout", 503, "missing", "enum", "one_side"])
async def test_gemini_recovery(problem):
    raw = extraction()
    if problem == "missing":
        del raw["confirmed"][0]["reason"]
    elif problem == "enum":
        raw["confirmed"][0]["kind"] = "unsupported"
    elif problem == "one_side":
        raw["unclear"][0]["evidence"] = "attendance tracking"
    else:
        raw = None
    calls = []
    result = await run(
        iter(
            [
                json.dumps(raw) if raw else problem,
                "\ufeff```json\n" + json.dumps(extraction()) + "\n```",
            ]
        ),
        calls,
    )
    assert result.original_request == LMS and len(calls) == 2
    assert calls[0]["max_tokens"] >= 16384
    fmt = calls[0]["response_format"]
    assert fmt["type"] == "json_schema"
    assert fmt["json_schema"]["schema"]["required"] == ["confirmed", "unclear", "missing"]
    feedback = calls[1]["messages"][1]["content"]
    if problem in ("missing", "enum"):
        assert "confirmed.0." in feedback
    if problem == "one_side":
        assert "unclear.0" in feedback and "both sides" in feedback


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("problem", "count", "code"),
    [
        (400, 1, "PROVIDER_UNAVAILABLE"),
        (429, 1, "PROVIDER_UNAVAILABLE"),
        (403, 1, "PROVIDER_UNAVAILABLE"),
        ("cut", 2, "INVALID_MODEL_OUTPUT"),
        ("timeout", 2, "PROVIDER_TIMEOUT"),
    ],
)
async def test_recovery_exhaustion(problem, count, code):
    calls = []
    with pytest.raises(AppError) as exc:
        await run(iter([problem] * 3), calls)
    assert exc.value.code == code and len(calls) == count


@pytest.mark.asyncio
async def test_repair_can_expose_a_new_failure_without_losing_valid_items():
    first = extraction()
    first['unclear'][0] = item('attendance tracking', 'Student attendance tracking is mandatory.')
    second = extraction()
    second['unclear'][0] = item('unsupported invented attendance tracking', sections[9], 'decision')
    calls = []
    result = await run(iter(map(json.dumps, [first, second, extraction()])), calls)
    assert len(calls) == 3
    assert result.requirements.confirmed[0].text == 'online examinations'
    assert any(r.evidence == sections[9] for r in result.requirements.unclear)


@pytest.mark.asyncio
async def test_identical_semantic_failure_stops_without_third_call():
    raw = extraction()
    raw['unclear'][0] = item('attendance tracking', 'Student attendance tracking is mandatory.')
    calls = []
    with pytest.raises(AppError):
        await run(iter([json.dumps(raw)] * 3), calls)
    assert len(calls) == 2


def test_split_explicit_feature_from_unsettled_details():
    raw = extraction()
    raw["confirmed"].pop(0)
    raw["unclear"][-1] = item(sections[7], kind="decision")
    groups = normalize_extraction(raw, LMS).requirements
    assert (
        groups.confirmed[-1].text == groups.confirmed[-1].evidence == "We need online examinations"
    )
    details = groups.unclear[-1]
    assert (
        details.text
        == details.evidence
        == "the examination duration, grading criteria and question formats have not been decided"
    )


@pytest.mark.parametrize("prefix", ["If funded, we need", "We might need", "We need optional"])
def test_split_never_promotes_tentative_scope(prefix):
    text = sections[7].replace("We need", prefix)
    groups = normalize_extraction(
        {"confirmed": [], "unclear": [item(text)], "missing": []}, text
    ).requirements
    assert not groups.confirmed


def test_split_rechecks_contradictions_and_exact_quotes():
    text = "We need reports, but the report format has not been decided."
    for source, quote in [(text + " Do not include reports.", text), (text, text + "...")]:
        with pytest.raises(ContractValidationError):
            normalize_extraction(
                {"confirmed": [], "unclear": [item(text, quote)], "missing": []}, source
            )


def test_full_optional_quote_preserves_feature_subject():
    from app.review.clarifications import feature_subject

    assert (
        feature_subject("We might need email reminders, but that has not been finalized.")
        == "email reminders"
    )
    assert feature_subject("We might need SMS if funded.") == "We might need SMS if funded"


@pytest.mark.asyncio
async def test_stalled_call_leaves_time_for_fallback():
    import asyncio

    class Stalled:
        def __init__(self):
            self.models = []

        async def extract_json(self, system_prompt, user_prompt, *, model, structured_output):
            self.models.append(model)
            if model == "primary":
                await asyncio.sleep(10)
            return extraction()

    provider = Stalled()
    async with asyncio.timeout(4):
        result = await _analyze_with_provider(
            LMS, provider, primary_model="primary", fallback_model="backup", timeout_seconds=4
        )
    assert provider.models == ["primary", "backup"]
    assert result.original_request == LMS


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "faults,expected,waits,success",
    [
        ([], ["p"], [], True),
        (["timeout"], ["p", "f"], [], True),
        (["connect"], ["p", "f"], [], True),
        ([502], ["p", "f"], [], True),
        ([503], ["p", "f"], [], True),
        ([504], ["p", "f"], [], True),
        ([429], ["p", "f"], [3], True),
        ([429, 429], ["p", "f"], [3], False),
        ([503, 503], ["p", "f"], [], False),
        ([401], ["p"], [], False),
        (["timeout", 503], ["p", "f", "p"], [2], True),
        (["timeout", 503, 503], ["p", "f", "p"], [2], False),
        (["timeout", 503, "bad"], ["p", "f", "p"], [2], False),
        ([503, "bad"], ["p", "f", "f"], [], True),
        (["bad", "timeout"], ["p", "p", "f"], [], True),
        (["long_wait"], ["p"], [], False),
    ],
)
async def test_resilient_transport(monkeypatch, faults, expected, waits, success):
    from unittest.mock import AsyncMock
    from app.engines.requirements import engine

    sleep = AsyncMock()
    monkeypatch.setattr(engine.asyncio, "sleep", sleep)
    monkeypatch.setattr(engine, "uniform", lambda *_: 1)
    calls = []

    def handle(request):
        fault = faults[len(calls)] if len(calls) < len(faults) else None
        calls.append(json.loads(request.content))
        assert request.extensions["timeout"]["read"] <= 20
        if fault == "timeout":
            raise httpx.ReadTimeout("test")
        if fault == "connect":
            raise httpx.ConnectError("test")
        if fault == "long_wait":
            return httpx.Response(503, headers={"Retry-After": "59"})
        if isinstance(fault, int):
            return httpx.Response(fault, headers={"Retry-After": "3"} if fault == 429 else {})
        raw = extraction()
        if fault == "bad":
            raw["unclear"][0]["evidence"] = "attendance tracking"
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(raw)}}]})

    settings = Settings(llm_base_url="https://example.org/v1", llm_model="p", llm_api_key=SecretStr("test"))
    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        pending = _analyze_with_provider(
            LMS, OpenAICompatibleProvider(settings, client), primary_model="p",
            fallback_model="f", timeout_seconds=60, retry_delay_seconds=1,
        )
        if success:
            assert (await pending).original_request == LMS
        else:
            with pytest.raises(AppError) as err:
                await pending
            assert err.value.code == ("INVALID_MODEL_OUTPUT" if faults[-1] == "bad" else "PROVIDER_UNAVAILABLE")
    assert [c["model"] for c in calls] == expected
    assert [c.args[0] for c in sleep.await_args_list] == waits
    if success and "bad" in faults:
        assert "unclear.0" in calls[-1]["messages"][1]["content"]


@pytest.mark.asyncio
async def test_task_cancellation_stops_provider_without_failover():
    import asyncio

    started = asyncio.Event()
    calls = []

    class Pending:
        async def extract_json(self, *args, **kwargs):
            calls.append(kwargs["model"])
            started.set()
            await asyncio.sleep(10)

    task = asyncio.create_task(_analyze_with_provider(
        LMS, Pending(), primary_model="p", fallback_model="f", timeout_seconds=60
    ))
    await asyncio.wait_for(started.wait(), 1)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert calls == ["p"]


@pytest.mark.asyncio
async def test_disconnected_client_does_not_start_fallback():
    from starlette.requests import Request
    from app.core import diagnostics

    async def receive():
        return {"type": "http.disconnect"}

    trace = diagnostics.AnalysisTrace(request=Request({"type": "http"}, receive))
    token = diagnostics._current.set(trace)
    calls = []
    try:
        with pytest.raises(AppError):
            await run(iter([503, json.dumps(extraction())]), calls)
        assert len(calls) == 1 and "client_disconnected" in trace.events
    finally:
        diagnostics._current.reset(token)
