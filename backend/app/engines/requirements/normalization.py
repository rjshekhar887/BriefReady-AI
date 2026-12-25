"""Strict parsing and normalization of provider extraction output."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.diagnostics import record
from app.core.errors import ContractValidationError
from app.core.validation import validate_analysis
from app.engines.requirements.evidence import (
    MissingConflictLabel,
    expand_exclusion_evidence,
    verify_exact_evidence,
    verify_missing_evidence,
    verify_semantic_support,
)
from app.schemas.models import AnalysisResult, Category, Kind, Requirement, RequirementGroups


class RawRequirement(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    id: str | None = None
    category: Category
    kind: Kind
    text: str = Field(min_length=1)
    evidence: str | None = None
    reason: str = Field(min_length=1)

    @model_validator(mode="after")
    def require_nonblank_text(self):
        if not self.text.strip() or not self.reason.strip():
            raise ValueError("Requirement text and reason must be nonblank")
        if self.evidence is not None and not self.evidence.strip():
            raise ValueError("Evidence must be nonempty or null")
        return self


class RawRequirementGroups(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    confirmed: list[RawRequirement]
    unclear: list[RawRequirement]
    missing: list[RawRequirement]


def normalize_extraction(raw: dict, original_request: str) -> AnalysisResult:
    parsed = RawRequirementGroups.model_validate(raw)

    normalized: dict[str, list[Requirement]] = {
        "confirmed": [],
        "unclear": [],
        "missing": [],
    }
    next_id = 1
    seen: set[tuple[str, str, str, str | None]] = set()

    for group_name in ("confirmed", "unclear", "missing"):
        for index, item in enumerate(getattr(parsed, group_name)):
            evidence = item.evidence
            text = item.text
            try:
                if group_name == "missing":
                    verify_missing_evidence(evidence)
                else:
                    if item.kind == "exclusion":
                        evidence = expand_exclusion_evidence(original_request, evidence)
                    verify_exact_evidence(original_request, evidence, item.kind)
                    args = (evidence or "", item.kind, group_name, original_request, item.category)
                    try:
                        verify_semantic_support(text, *args)
                    except MissingConflictLabel:
                        text = f"Conflict — {text}"
                        verify_semantic_support(text, *args)
                        record("conflict_label")
            except ContractValidationError as exc:
                exc.field_path = f"{group_name}.{index}"
                raise

            evidence_key = evidence
            duplicate_key = (
                " ".join(text.lower().split()),
                item.category,
                item.kind,
                evidence_key,
            )
            if duplicate_key in seen:
                continue
            seen.add(duplicate_key)

            requirement = Requirement(
                id=f"REQ-{next_id:03d}",
                category=item.category,
                kind=item.kind,
                text=text,
                evidence=evidence,
                reason=item.reason,
            )
            normalized[group_name].append(requirement)
            next_id += 1

    result = AnalysisResult(
        original_request=original_request,
        requirements=RequirementGroups(
            confirmed=normalized["confirmed"],
            unclear=normalized["unclear"],
            missing=normalized["missing"],
        ),
    )
    validate_analysis(result, original_request)
    return result
