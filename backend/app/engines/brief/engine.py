"""Public deterministic interface for brief generation."""

from app.engines.brief.checklist import generate_deliverables
from app.engines.brief.generator import generate_project_brief
from app.engines.brief.questions import generate_clarification_questions
from app.engines.brief.validation import validate_brief_input, validate_brief_output
from app.schemas.models import AnalysisResult, BriefResult


def generate_brief(analysis: AnalysisResult) -> BriefResult:
    analysis = validate_brief_input(analysis)
    result = BriefResult(
        brief=generate_project_brief(analysis),
        deliverables=generate_deliverables(analysis),
        questions=generate_clarification_questions(analysis),
    )
    validate_brief_output(analysis, result)
    return result
