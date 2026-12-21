"""Deterministic integrity checks. Semantic entailment still needs engine checks."""
from collections.abc import Iterable
from app.core.errors import ContractValidationError
from app.schemas.models import AnalysisResult, BriefResult, ProjectResult

def _unique(ids: Iterable[str], label: str) -> None:
    values = list(ids)
    if len(set(values)) != len(values):
        raise ContractValidationError(f"Duplicate {label} IDs")

def validate_analysis(analysis: AnalysisResult, request_text: str | None = None) -> None:
    if request_text is not None and analysis.original_request != request_text:
        raise ContractValidationError("Original request was altered")
    groups = analysis.requirements
    _unique((req.id for req in groups.confirmed + groups.unclear + groups.missing), "requirement")
    for req in groups.confirmed + groups.unclear:
        if not req.evidence or req.evidence not in analysis.original_request:
            raise ContractValidationError("Evidence must be an exact original source substring")
    for req in groups.missing:
        if req.evidence is not None:
            raise ContractValidationError("Missing requirement evidence must be null")

def validate_brief_ids(result: BriefResult) -> None:
    _unique((item.id for item in result.deliverables), "deliverable")
    _unique((item.id for item in result.questions), "question")

def _references(ids: list[str], allowed: set[str], label: str) -> None:
    if not ids or not set(ids) <= allowed or len(ids) != len(set(ids)):
        raise ContractValidationError(f"Invalid {label} requirement references")

def validate_brief(analysis: AnalysisResult, result: BriefResult) -> None:
    validate_analysis(analysis)
    validate_brief_ids(result)
    groups = analysis.requirements
    confirmed = {req.id for req in groups.confirmed}
    actionable = {req.id for req in groups.confirmed if req.kind == "deliverable"}
    unresolved = {req.id for req in groups.unclear + groups.missing}
    for section in result.brief.sections:
        for item in section.items:
            _references(item.requirement_ids, confirmed, "brief item")
    for item in result.deliverables:
        _references(item.requirement_ids, actionable, "deliverable")
    for question in result.questions:
        _references(question.requirement_ids, unresolved, "question")

def validate_project(result: ProjectResult, request_text: str) -> None:
    """Check source preservation and all cross-module references."""
    validate_analysis(result, request_text)
    validate_brief(result, result)
