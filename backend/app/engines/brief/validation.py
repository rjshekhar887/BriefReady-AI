"""Input and output validation for the deterministic brief engine."""

from app.core.validation import validate_analysis, validate_brief
from app.schemas.models import AnalysisResult, BriefResult


def validate_brief_input(analysis: AnalysisResult) -> AnalysisResult:
    if not isinstance(analysis, AnalysisResult):
        raise TypeError("analysis must be an AnalysisResult")
    validated = AnalysisResult.model_validate(analysis)
    validate_analysis(validated)
    return validated


def validate_brief_output(analysis: AnalysisResult, result: BriefResult) -> None:
    validate_brief(analysis, result)
