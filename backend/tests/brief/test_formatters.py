import json
from pathlib import Path

from app.engines.brief.engine import generate_brief
from app.engines.brief.formatter import (
    format_brief_markdown,
    format_brief_plain_text,
    format_deliverables,
    format_questions,
)
from app.schemas.models import AnalysisResult

FIXTURES = Path(__file__).resolve().parents[3] / "contracts" / "fixtures"


def test_brief_formatters_display_empty_sections_as_to_be_confirmed():
    source = AnalysisResult(
        original_request="Please prepare a project.",
        requirements={"confirmed": [], "unclear": [], "missing": []},
    )
    brief = generate_brief(source).brief

    markdown = format_brief_markdown(brief)
    plain_text = format_brief_plain_text(brief)
    assert "## Objective\n- To be confirmed" in markdown
    assert "Content and responsibilities" in markdown
    assert "Constraints and exclusions" in markdown
    assert "Other confirmed information" in markdown
    assert plain_text.count("To be confirmed") == 12


def test_copy_ready_formatters_include_reference_ids_and_priority():
    data = json.loads((FIXTURES / "analysis-result.json").read_text(encoding="utf-8"))
    result = generate_brief(AnalysisResult.model_validate(data))

    assert "Requirements: REQ-001" in format_brief_markdown(result.brief)
    assert "Requirements: REQ-001" in format_deliverables(result.deliverables)
    assert "[HIGH]" in format_questions(result.questions)


def test_empty_checklist_and_questions_have_honest_messages():
    assert "No confirmed deliverables." in format_deliverables([])
    assert "No clarification questions." in format_questions([])
