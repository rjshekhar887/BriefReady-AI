"""Frozen BriefReady AI v1 contract. All strings are preserved verbatim."""
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

def _nonblank(value: str) -> str:
    if not value.strip():
        raise ValueError("Must not be blank")
    return value

NonBlank = Annotated[str, Field(min_length=1, pattern=r"\S"), AfterValidator(_nonblank)]
RequestText = Annotated[str, Field(min_length=1, max_length=10000, pattern=r"\S"), AfterValidator(_nonblank)]
Category = Literal["scope", "objective", "functionality", "design", "technical", "content", "responsibility", "timeline", "budget", "constraint", "acceptance", "deployment", "other"]
Kind = Literal["deliverable", "constraint", "exclusion", "decision", "context"]
SectionKey = Literal["objective", "scope", "features", "design", "technical", "content", "responsibilities", "constraints", "exclusions", "timeline", "budget", "deployment", "acceptance", "other"]
SECTION_ORDER: tuple[SectionKey, ...] = ("objective", "scope", "features", "design", "technical", "content", "responsibilities", "constraints", "exclusions", "timeline", "budget", "deployment", "acceptance", "other")
SECTION_LABELS = dict(zip(SECTION_ORDER, ("Project Objective", "Project Scope", "Features", "Design", "Technical Requirements", "Content", "Responsibilities", "Constraints", "Exclusions", "Timeline", "Budget", "Deployment", "Acceptance Criteria", "Other")))
Priority = Literal["high", "medium", "low"]
ErrorCode = Literal["INVALID_INPUT", "PROVIDER_NOT_CONFIGURED", "PROVIDER_TIMEOUT", "PROVIDER_UNAVAILABLE", "INVALID_MODEL_OUTPUT", "INTERNAL_ERROR"]
References = Annotated[list[NonBlank], Field(min_length=1)]

class ContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, revalidate_instances="always")

class AnalyzeRequest(ContractModel):
    request_text: RequestText

class Requirement(ContractModel):
    id: NonBlank
    category: Category
    kind: Kind
    text: NonBlank
    evidence: NonBlank | None
    reason: NonBlank

class RequirementGroups(ContractModel):
    confirmed: list[Requirement]
    unclear: list[Requirement]
    missing: list[Requirement]

class AnalysisResult(ContractModel):
    original_request: RequestText
    requirements: RequirementGroups

    @model_validator(mode="after")
    def validate_integrity(self):
        from app.core.validation import validate_analysis
        validate_analysis(self)
        return self

class BriefItem(ContractModel):
    text: NonBlank
    requirement_ids: References

class BriefSection(ContractModel):
    key: SectionKey
    label: NonBlank
    items: list[BriefItem]

class ProjectBrief(ContractModel):
    title: NonBlank
    sections: Annotated[list[BriefSection], Field(min_length=14, max_length=14)]

    @model_validator(mode="after")
    def validate_sections(self):
        if tuple(section.key for section in self.sections) != SECTION_ORDER:
            raise ValueError("Sections must occur exactly once in canonical order")
        return self

class Deliverable(ContractModel):
    id: NonBlank
    text: NonBlank
    requirement_ids: References

class ClarificationQuestion(ContractModel):
    id: NonBlank
    text: NonBlank
    priority: Priority
    requirement_ids: References

class BriefResult(ContractModel):
    brief: ProjectBrief
    deliverables: list[Deliverable]
    questions: list[ClarificationQuestion]

    @model_validator(mode="after")
    def validate_ids(self):
        from app.core.validation import validate_brief_ids
        validate_brief_ids(self)
        return self

class ProjectResult(AnalysisResult, BriefResult):
    @model_validator(mode="after")
    def validate_references(self):
        from app.core.validation import validate_brief
        validate_brief(self, self)
        return self

class ErrorDetail(ContractModel):
    code: ErrorCode
    message: NonBlank
    retryable: bool

class ErrorResponse(ContractModel):
    error: ErrorDetail
