import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.errors import ContractValidationError
from app.engines.brief.engine import generate_brief
from app.schemas.models import (
    AnalysisResult,
    BriefResult,
    SECTION_ORDER,
)

FIXTURES = Path(__file__).resolve().parents[3] / "contracts" / "fixtures"


def fixture(name: str):
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


def analysis(name: str = "analysis-result") -> AnalysisResult:
    return AnalysisResult.model_validate(fixture(name))


def test_generates_contract_valid_result_and_maps_confirmed_requirements():
    source = analysis()
    result = generate_brief(source)

    assert isinstance(result, BriefResult)
    assert [section.key for section in result.brief.sections] == list(SECTION_ORDER)
    assert result.brief.title == "Project Brief"
    assert [
        item.text
        for section in result.brief.sections
        for item in section.items
    ] == [
        "Build an e-commerce website",
        "Implement a payment system",
        "Implement an admin dashboard",
    ]
    assert result.model_dump(mode="json")["brief"] == fixture("brief-result")["brief"]


def test_complete_fixture_preserves_numbers_dates_currency_and_exclusions():
    result = generate_brief(analysis("analysis-complete"))
    sections = {section.key: section for section in result.brief.sections}

    assert sections["scope"].items[0].text == "Create a one-page portfolio"
    assert sections["budget"].items[0].text == "Budget is INR 5000"
    assert sections["timeline"].items[0].text == "Deliver by 31 January 2027"
    assert sections["exclusions"].items[0].text == "No login"
    assert not result.questions
    assert [item.text for item in result.deliverables] == [
        "Create a one-page portfolio",
        "Deploy to the client hosting",
    ]
    assert all(
        "No login" != item.text
        for item in result.deliverables
    )


def test_exclusion_is_not_a_deliverable_and_stays_in_exclusions():
    result = generate_brief(analysis("analysis-exclusions"))
    sections = {section.key: section for section in result.brief.sections}

    assert sections["exclusions"].items[0].text == "Do not include payments"
    assert [item.text for item in result.deliverables] == ["Build a portfolio website"]


def test_maps_each_category_and_exclusion_kind_to_its_canonical_section():
    cases = [
        ("objective", "decision", "Improve product discovery", "objective"),
        ("scope", "context", "Build a portfolio website", "scope"),
        ("functionality", "deliverable", "Add a search feature", "features"),
        ("design", "constraint", "Use the supplied visual style", "design"),
        ("technical", "constraint", "Use HTML and CSS", "technical"),
        ("content", "context", "Include the supplied product copy", "content"),
        ("responsibility", "constraint", "Client supplies all images", "responsibilities"),
        ("constraint", "constraint", "Keep the page under 2 MB", "constraints"),
        ("timeline", "constraint", "Deliver by 1 March 2027", "timeline"),
        ("budget", "constraint", "Budget is INR 5000", "budget"),
        ("deployment", "deliverable", "Deploy to client hosting", "deployment"),
        ("acceptance", "constraint", "Page loads successfully", "acceptance"),
        ("other", "context", "Use the existing brand name", "other"),
        ("functionality", "exclusion", "Do not add payment processing", "exclusions"),
    ]
    request_text = " ".join(case[2] for case in cases)
    requirements = [
        {
            "id": f"REQ-{index:03d}",
            "category": category,
            "kind": kind,
            "text": text,
            "evidence": text,
            "reason": "Explicitly stated.",
        }
        for index, (category, kind, text, _) in enumerate(cases, start=1)
    ]
    source = AnalysisResult(
        original_request=request_text,
        requirements={"confirmed": requirements, "unclear": [], "missing": []},
    )
    result = generate_brief(source)
    items_by_section = {
        section.key: [item.text for item in section.items]
        for section in result.brief.sections
    }

    for _, _, text, section_key in cases:
        assert text in items_by_section[section_key]


def test_unresolved_requirements_create_contextual_questions_and_stay_out_of_brief():
    result = generate_brief(analysis())

    assert [question.text for question in result.questions] == [
        "What is the exact delivery deadline?",
        "What is the project budget?",
        "Which pages are required?",
        "Which payment gateway should be used?",
        "What should administrators be able to do in the admin dashboard?",
        "What acceptance criteria will define completion?",
        "What visual style or reference should the website follow?",
        "Who is responsible for supplying content?",
    ]
    assert all(
        reference_id in {
            requirement.id
            for requirement in (
                analysis().requirements.unclear + analysis().requirements.missing
            )
        }
        for question in result.questions
        for reference_id in question.requirement_ids
    )


def test_conflicting_pages_remain_unresolved_and_question_preserves_counts():
    result = generate_brief(analysis("analysis-conflicting-pages"))

    assert result.questions[0].text == "Should the website contain 5 pages or 8 pages?"
    assert result.questions[0].priority == "high"
    assert result.questions[0].requirement_ids == ["REQ-002"]


def test_question_priorities_are_sorted_high_to_low_stably():
    result = generate_brief(analysis())
    priorities = [question.priority for question in result.questions]

    assert priorities == ["high"] * 6 + ["medium"] * 2
    assert priorities == sorted(priorities, key={"high": 0, "medium": 1, "low": 2}.get)


def test_deduplicates_equivalent_deliverables_and_preserves_all_references():
    data = fixture("analysis-result")
    duplicate = dict(data["requirements"]["confirmed"][0])
    duplicate["id"] = "REQ-012"
    duplicate["text"] = "  BUILD AN E-COMMERCE WEBSITE  "
    data["requirements"]["confirmed"].append(duplicate)
    result = generate_brief(AnalysisResult.model_validate(data))

    assert result.deliverables[0].text == "Build an e-commerce website"
    assert result.deliverables[0].requirement_ids == ["REQ-001", "REQ-012"]
    assert result.brief.sections[1].items[0].requirement_ids == ["REQ-001"]
    assert result.brief.sections[1].items[1].requirement_ids == ["REQ-012"]


def test_deduplicates_equivalent_questions_and_preserves_unresolved_references():
    data = fixture("analysis-result")
    duplicate = dict(data["requirements"]["missing"][0])
    duplicate["id"] = "REQ-012"
    data["requirements"]["missing"].append(duplicate)
    result = generate_brief(AnalysisResult.model_validate(data))
    budget = next(question for question in result.questions if "budget" in question.text)

    assert budget.requirement_ids == ["REQ-006", "REQ-012"]
    assert len({question.id for question in result.questions}) == len(result.questions)


def test_suppresses_question_when_that_information_is_already_confirmed():
    data = fixture("analysis-result")
    data["original_request"] += " Build an e-commerce website with home and contact pages."
    data["requirements"]["confirmed"][0]["text"] = (
        "Build an e-commerce website with home and contact pages"
    )
    data["requirements"]["confirmed"][0]["evidence"] = (
        "Build an e-commerce website with home and contact pages"
    )
    data["requirements"]["missing"] = [
        item
        for item in data["requirements"]["missing"]
        if item["id"] != "REQ-007"
    ]
    result = generate_brief(AnalysisResult.model_validate(data))

    assert "Which pages are required?" not in [question.text for question in result.questions]


def test_empty_groups_produce_empty_items_and_no_checklist_or_questions():
    source = AnalysisResult(
        original_request="Please prepare a project.",
        requirements={"confirmed": [], "unclear": [], "missing": []},
    )
    result = generate_brief(source)

    assert all(not section.items for section in result.brief.sections)
    assert result.deliverables == []
    assert result.questions == []


def test_exact_duplicate_brief_items_merge_only_within_their_section():
    data = fixture("analysis-result")
    duplicate = dict(data["requirements"]["confirmed"][0])
    duplicate["id"] = "REQ-012"
    data["requirements"]["confirmed"].append(duplicate)
    result = generate_brief(AnalysisResult.model_validate(data))

    assert result.brief.sections[1].items[0].requirement_ids == ["REQ-001", "REQ-012"]


def test_output_is_deterministic_for_identical_analysis():
    source = analysis()

    assert generate_brief(source).model_dump(mode="json") == generate_brief(
        source
    ).model_dump(mode="json")


def test_rejects_wrong_input_type_and_malformed_analysis_instances():
    with pytest.raises(TypeError, match="AnalysisResult"):
        generate_brief({})

    source = analysis()
    malformed = source.model_copy(update={"original_request": "changed request"})
    with pytest.raises((ContractValidationError, ValidationError)):
        generate_brief(malformed)


def test_rejects_invalid_analysis_fixture():
    with pytest.raises(ValidationError):
        AnalysisResult.model_validate(fixture("analysis-invalid-evidence"))
