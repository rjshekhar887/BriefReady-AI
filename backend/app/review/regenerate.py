"""Replay decisions against a signed extraction. No project storage or model calls."""

import hashlib
import hmac
import secrets
from typing import Annotated

from pydantic import Field, model_validator

from app.core.config import get_settings
from app.core.errors import AppError
from app.engines.brief.checklist import generate_deliverables
from app.engines.brief.generator import generate_project_brief
from app.review.clarifications import Answer, Decision, resolve
from app.review.evidence import Trace, trace_analysis
from app.review.readiness import Assessment, assess
from app.schemas.models import (
    AnalysisResult,
    BriefResult,
    ClarificationQuestion,
    ContractModel,
    RequirementGroups,
)

_LOCAL_KEY = secrets.token_bytes(32)
Signature = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


def sign(base: AnalysisResult) -> str:
    key = get_settings().review_signing_key.get_secret_value().encode() or _LOCAL_KEY
    return hmac.new(key, base.model_dump_json().encode(), hashlib.sha256).hexdigest()


class RegenerateRequest(ContractModel):
    base: AnalysisResult
    signature: Signature
    answers: Annotated[list[Answer], Field(max_length=50)]

    @model_validator(mode="after")
    def unique_answers(self):
        if len({a.question_id for a in self.answers}) != len(self.answers):
            raise ValueError("Duplicate question")
        if sum(len(a.answer) for a in self.answers) > 10000:
            raise ValueError("Answers too long")
        return self


class Review(BriefResult):
    base: AnalysisResult
    signature: Signature
    requirements: RequirementGroups
    decisions: list[Decision]
    traces: list[Trace]
    assessment: Assessment


def regenerate(payload: RegenerateRequest) -> Review:
    if not hmac.compare_digest(sign(payload.base), payload.signature):
        raise AppError("INVALID_INPUT")
    return review(payload.base, {a.question_id: a.answer for a in payload.answers})


def review(base: AnalysisResult, answers: dict[str, str]) -> Review:
    try:
        groups, decisions = resolve(base, answers)
    except ValueError:
        raise AppError("INVALID_INPUT") from None
    # The v1 analysis validator correctly prohibits null confirmed evidence.
    # Feed only the effective groups to the pure renderers, never fake a v1 source.
    questions = [
        ClarificationQuestion(**q.model_dump(include=set(ClarificationQuestion.model_fields)))
        for q in decisions
        if q.status != "resolved"
    ]
    return Review(
        base=base,
        signature=sign(base),
        requirements=groups,
        traces=trace_analysis(base),
        assessment=assess(groups, decisions),
        decisions=decisions,
        questions=questions,
        brief=generate_project_brief(groups),
        deliverables=generate_deliverables(groups),
    )
