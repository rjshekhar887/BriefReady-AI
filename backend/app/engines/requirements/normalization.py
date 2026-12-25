"""Strict parsing and normalization of provider extraction output."""

import re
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


# Split only an explicit, standalone request followed by undecided attributes
# of the same noun. Do not turn conditional, quoted or disputed scope into work.
_REQUEST_WITH_DETAILS = re.compile(
    r"(?:^|(?<=[.!?])\s+|\n\n)(?P<request>We need (?P<feature>(?:[\w-]+ ){0,3}"
    r"(?P<noun>[a-z]{3,})s)), but (?P<details>the (?P=noun) "
    r"(?:duration|format|size|layout|frequency|schedule|design|color|length|details)"
    r"[^.!?;\n]*? (?:has|have) not (?:yet )?been (?:decided|finalized|defined))"
    r"(?=\.|$)",
    re.IGNORECASE,
)


def _separate_requested_features(parsed: RawRequirementGroups, source: str) -> None:
    for match in _REQUEST_WITH_DETAILS.finditer(source):
        feature = match["feature"].lower()
        if re.search(
            r"\b(?:no|not|maybe|optional|possible|future|to|if|without|fewer|less)\b", feature
        ):
            continue
        if any(feature in item.text.lower() for item in parsed.confirmed):
            continue
        request, details = match["request"], match["details"]
        sentence = source[match.start("request") : match.end("details")]
        for item in parsed.unclear:
            if not item.evidence or item.evidence.removesuffix(".") not in (sentence, details):
                continue
            if item.text.removesuffix(".") not in (sentence, details) or item.kind == "exclusion":
                continue
            if item.evidence not in source or (
                item.text.startswith(request) and request not in item.evidence
            ):
                continue
            # Both items go through the same exact, semantic and conflict checks
            # as any provider item. Never reconstruct a quotation from pieces.
            parsed.confirmed.append(
                RawRequirement(
                    category="functionality",
                    kind="deliverable",
                    text=request,
                    evidence=request,
                    reason="Explicitly requested separately from undecided details.",
                )
            )
            if item.text.rstrip(".") == sentence:
                item.text = details
                item.evidence = details
            record("split_details")
            break


def normalize_extraction(raw: dict, original_request: str) -> AnalysisResult:
    parsed = RawRequirementGroups.model_validate(raw)
    _separate_requested_features(parsed, original_request)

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
