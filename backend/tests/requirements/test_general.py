import json
from pathlib import Path
import pytest
from app.engines.requirements.normalization import normalize_extraction
from app.engines.requirements.engine import _analyze_with_provider
from app.engines.brief.questions import generate_clarification_questions
from app.core.errors import AppError, ContractValidationError

folder = Path(__file__).parent / "general"


def item(t, k="deliverable", e=None):
    return dict(category="functionality", kind=k, text=t, evidence=e or t, reason="Explicit source")


def raw(*confirmed):
    return dict(confirmed=list(confirmed), unclear=[], missing=[])


@pytest.mark.parametrize(
    "line", [line for f in folder.glob("*.txt") for line in f.read_text().splitlines()]
)
def test_domains(line):
    _, *parts = line.split("|")
    source = " ".join(x.lstrip("!?+") for x in parts)
    data = raw()
    for part in parts:
        t = part.lstrip("!?+")
        if part.startswith("+"):
            data["unclear"].append(item("Conflict — " + t.split(".")[0][8:], "decision", t))
        elif part.startswith("?") or any(
            v in t for v in ("undecided", "not been", "remain open", "remains open")
        ):
            data["unclear"].append(item(t, "decision"))
        else:
            data["confirmed"].append(
                item(t, "exclusion" if part.startswith("!") else "deliverable")
            )
    result = normalize_extraction(data, source)
    g = result.requirements
    for i in g.confirmed + g.unclear:
        assert i.evidence in source
    for part in parts:
        if part.startswith(("?", "+")):
            assert any(i.evidence == part[1:] for i in g.unclear)
        elif part.startswith("!"):
            assert any(i.kind == "exclusion" and i.evidence == part[1:] for i in g.confirmed)
        else:
            assert any(i.evidence.startswith(part.split(",")[0]) for i in g.confirmed)
    if data["unclear"]:
        assert generate_clarification_questions(result)


def test_food():
    s = json.loads((folder / "food.json").read_text())["request_text"]
    parts = s.split("\n\n")
    d = raw(*(item(parts[i]) for i in (0, 1, 2, 3, 4, 9, 10, 11)), item(parts[12], "exclusion"))
    d["unclear"] = [item("Conflict — online payments", "decision", parts[6])] + [
        item(parts[i], "decision") for i in (5, 7, 8, 13)
    ]
    result = normalize_extraction(d, s)
    from app.review.clarifications import questions_for

    questions = questions_for(result)
    assert any(q.text.startswith("Could you specify the discount rules") for q in questions)
    assert len(s) == 1373
    for index in (5, 8):
        scope, details = parts[index].split(", but ")
        assert any(i.text == scope for i in result.requirements.confirmed)
        assert any(i.text == details.rstrip(".") for i in result.requirements.unclear)
    assert any(
        "online payments" in q.text.lower() for q in generate_clarification_questions(result)
    )
    with pytest.raises(ContractValidationError):
        normalize_extraction(raw(item(parts[7])), s)


@pytest.mark.asyncio
@pytest.mark.parametrize("unrelated", [False, True])
async def test_targeted_patch(unrelated):
    first = "List houses."
    second = "Show prices."

    class Provider:
        calls = 0

        async def extract_json(self, system, user, **kw):
            self.calls += 1
            if self.calls == 1:
                return raw(item(first), item("Show prices and addresses", "deliverable", second))
            assert "ONLY corrections" in user
            return raw(
                item("List houses", e=first + " " + second), item(first if unrelated else second)
            )

    p = Provider()
    if unrelated:
        with pytest.raises(AppError):
            await _analyze_with_provider(first + " " + second, p)
    else:
        result = await _analyze_with_provider(first + " " + second, p)
        assert [i.text for i in result.requirements.confirmed] == [first, second]
    assert p.calls == 2


def test_resource_condition_is_local():
    budget = "The budget is ₹3,00,000."
    date = "Launch by May 15, 2027."
    feature = "We might add reports if the budget permits."
    s = " ".join([feature, budget, date])
    assert len(normalize_extraction(raw(item(budget), item(date)), s).requirements.confirmed) == 2
    with pytest.raises(ContractValidationError):
        normalize_extraction(raw(item("reports", "deliverable", feature)), s)


@pytest.mark.asyncio
async def test_missing_item_patch_can_retain_label_without_unrelated_quote():
    from app.engines.requirements.provider import _gemini_format

    schemas = _gemini_format()["json_schema"]["schema"]["properties"]
    assert "evidence" not in schemas["missing"]["items"]["properties"]
    assert schemas["unclear"]["items"]["properties"]["evidence"] == {"type": "string"}
    source = "Build a directory."
    gap = dict(item("Hosting platform", "decision", source), category="deployment")

    class Provider:
        calls = 0

        async def extract_json(self, system, user, **kw):
            self.calls += 1
            if self.calls == 1:
                return {**raw(item(source)), "missing": [gap]}
            assert "Hosting platform" in user
            return {**raw(), "missing": [{k: v for k, v in gap.items() if k != "evidence"}]}

    result = await _analyze_with_provider(source, Provider())
    assert result.requirements.confirmed[0].text == source
    assert result.requirements.missing[0].evidence is None


def test_deadline_does_not_answer_unrelated_duration():
    source = "Deliver by March 1, 2028."
    data = raw(dict(item(source, "constraint"), category="timeline"))
    data["missing"] = [
        dict(item("Backup retention period", "decision"), category="timeline", evidence=None)
    ]
    result = normalize_extraction(data, source)
    questions = generate_clarification_questions(result)
    assert len(questions) == 1
    assert "retention period" in questions[0].text


def test_omitted_standalone_exclusion_is_preserved_without_deciding_disputes():
    feature = "Publish a calendar."
    for end, count in [
        ("Do not include surveys.", 1),
        ("Include surveys. Do not include surveys.", 0),
        ("Do not include surveys unless approved.", 0),
    ]:
        g = normalize_extraction(raw(item(feature)), feature + " " + end).requirements
        assert len([i for i in g.confirmed if i.kind == "exclusion"]) == count


def test_quoted_exclusion_in_missing_is_reconciled_only_with_verified_scope():
    source = "Show distances. Do not include directions."
    exclusion = item("Do not include directions.", "exclusion")
    data = raw(item("Show distances."))
    data["missing"] = [dict(exclusion, evidence=None)]
    result = normalize_extraction(data, source)
    assert not result.requirements.missing
    assert result.requirements.confirmed[-1].evidence == exclusion["text"]
    with pytest.raises(ContractValidationError):
        normalize_extraction(data, "Show distances.")


def test_only_verbatim_uncertainty_survives_bad_paraphrase():
    quote = "We might add notifications."
    data = raw()
    data["unclear"] = [item("SMS notifications", "decision", quote)]
    result = normalize_extraction(data, quote)
    assert result.requirements.unclear[0].text == quote
    assert not result.requirements.confirmed
    with pytest.raises(ContractValidationError):
        normalize_extraction(dict(raw(), unclear=[item("Insurance", "decision", quote)]), quote)


@pytest.mark.parametrize("reverse", [True, False])
def test_fallback_echoes_do_not_double_count_the_same_decision(reverse):
    pair = "We require stock alerts, but the alert thresholds remain open."
    dispute = "Include gift wrapping. However, do not include gift wrapping."
    data = raw()
    data["unclear"] = [
        item("Alert thresholds for stock alerts need confirmation", "decision", pair),
        item("Conflict — " + dispute, "decision", dispute),
        dict(item("Conflict — Include gift wrapping", "decision", dispute), category="technical"),
    ]
    if reverse:
        data["unclear"].reverse()
    result = normalize_extraction(data, pair + " " + dispute)
    assert {r.text for r in result.requirements.unclear} == {
        "the alert thresholds remain open", "Conflict — " + dispute
    }


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (
            "Airport transfer booking may be added later if the remaining budget permits.",
            "Should we include airport transfer booking if the remaining budget permits?",
        ),
        (
            "Multilingual support requires management approval.",
            "Will management approve multilingual support?",
        ),
    ],
)
def test_conditional_feature_questions_are_clear_and_actionable(source, expected):
    result = normalize_extraction(
        {
            "confirmed": [],
            "unclear": [item(source, "decision", source)],
            "missing": [],
        },
        source,
    )
    questions = generate_clarification_questions(result)

    assert len(questions) == 1
    assert questions[0].text == expected


def test_conflicting_release_dates_get_a_specific_question():
    source = (
        "The initial release must be delivered by April 30, 2027. "
        "However, our marketing team expects the complete platform to launch "
        "by April 15, 2027. These dates have not been reconciled."
    )
    conflict = {
        "category": "timeline",
        "kind": "decision",
        "text": "Conflict — " + source,
        "evidence": source,
        "reason": "The two release dates disagree.",
    }
    result = normalize_extraction(
        {"confirmed": [], "unclear": [conflict], "missing": []},
        source,
    )

    questions = generate_clarification_questions(result)

    assert len(questions) == 1
    assert questions[0].text == (
        "Which release date should take precedence: "
        "April 30, 2027 or April 15, 2027?"
    )


def test_maintenance_budget_question_is_specific_and_grounded():
    source = "The maximum budget is ₹1,20,000. Post-launch maintenance responsibilities have not been decided."
    data = {
        "confirmed": [
            {
                "category": "budget",
                "kind": "constraint",
                "text": "The maximum budget is ₹1,20,000.",
                "evidence": "The maximum budget is ₹1,20,000.",
                "reason": "Explicit source",
            }
        ],
        "unclear": [],
        "missing": [
            {
                "category": "budget",
                "kind": "decision",
                "text": "Project budget for post-launch maintenance",
                "evidence": None,
                "reason": "Maintenance budget is not specified.",
            }
        ],
    }
    result = normalize_extraction(data, source)

    questions = generate_clarification_questions(result)

    assert len(questions) == 1
    assert questions[0].text == (
        "Should post-launch maintenance costs be covered by the stated project budget or funded separately?"
    )
