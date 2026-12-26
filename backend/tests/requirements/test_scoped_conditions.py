"""Synthetic stakeholder requests with independent commitments and conditions."""
from pathlib import Path

import pytest

from app.core.errors import ContractValidationError
from app.engines.requirements.evidence import verify_semantic_support
from app.engines.requirements.normalization import normalize_extraction
from app.review.regenerate import review


def verify(label, source):
    verify_semantic_support(label, label, "deliverable", "confirmed", source, "functionality")


def test_hospital_evidence_scope():
    source = (Path(__file__).parent / "fixtures/hospital.txt").read_text().strip()
    paragraphs = source.split("\n\n")
    for label in [paragraphs[i] for i in (1, 2, 3, 4, 8)] + [
        "Our initial budget is ₹12,00,000",
        "Patient records from the last five years must be migrated.",
    ]:
        assert label in source
        verify(label, source)
    for label in [paragraphs[10], "Additional languages may be introduced later depending on patient demand.",
                  "a possible additional ₹3,00,000 subject to management approval"]:
        with pytest.raises(ContractValidationError):
            verify(label, source)


@pytest.mark.parametrize("actor,action,proposal", [
    ("Patients", "book appointments", "appointment reminders"),
    ("Merchants", "manage orders", "order recommendations"),
    ("Banks", "verify transfers", "transfer notifications"),
    ("Students", "submit assignments", "assignment previews"),
    ("Accountants", "approve invoices", "invoice forecasting"),
    ("Drivers", "track deliveries", "delivery analytics"),
    ("Citizens", "renew permits", "permit reminders"),
    ("Subscribers", "export reports", "report templates"),
    ("Organizers", "publish schedules", "schedule alerts"),
    ("Restaurants", "edit menus", "menu translations"),
])
@pytest.mark.parametrize("mode", ["short", "budget", "deadline"])
def test_independent_scope(actor, action, proposal, mode):
    feature = f"{actor} must {action}."
    tentative = f"We may add {proposal} if funding permits."
    exclusion = "Do not include advertising."
    dispute = {
        "short": "",
        "budget": "Finance sets a budget of €50,000. Operations requests a budget of €80,000.",
        "deadline": "Sales requires launch by May 5, 2028. Engineering requests launch by June 7, 2028.",
    }[mode]
    source = " ".join([feature, tentative, exclusion, dispute]).strip()
    if mode != "short":
        source += " The vendor must integrate with our existing identity service."
    if mode == "deadline" and actor == "Citizens":
        source += " Supplied catalog copy. " + "Regional directory. " * 475
        assert 9500 < len(source) <= 10000

    def item(quote, kind, label=None):
        return dict(text=label or quote, evidence=quote, reason="Source", category="scope", kind=kind)

    raw = dict(confirmed=[item(feature, "deliverable"), item(exclusion, "exclusion")],
               unclear=[item(tentative, "decision")], missing=[])
    if dispute:
        raw["unclear"].append(item(dispute, "decision", "Conflict — " + dispute))
        raw["confirmed"].append(item("The vendor must integrate with our existing identity service.", "deliverable"))
    result = review(normalize_extraction(raw, source), {})
    assert result.requirements.confirmed[0].text == feature
    assert result.requirements.unclear[0].text == tentative
    assert all(r.evidence in source for r in result.requirements.confirmed + result.requirements.unclear)
    assert result.assessment.blockers == int(bool(dispute))
    assert result.assessment.score < 100
    assert {q.text for q in result.questions} == {r.action for r in result.assessment.risks}
    with pytest.raises(ContractValidationError):
        verify(tentative, source)


def test_budget_without_separator():
    base = "Initial budget is €85,000"
    extra = "a possible additional €10,000 subject to board approval"
    source = f"{base} with {extra}."
    verify(base, source)
    with pytest.raises(ContractValidationError):
        verify(extra, source)


def test_mixed_commitments():
    source = (Path(__file__).parent / "fixtures/hospital.txt").read_text().strip()
    spans = [source.split("\n\n")[i].rstrip(".").split(", but ") for i in (7, 12, 15)]
    raw = dict(confirmed=[], missing=[], unclear=[dict(
        text=spans[0][0], evidence=spans[0][0], category="technical",
        kind="decision", reason="Details unknown",
    )])
    groups = normalize_extraction(raw, source).requirements
    for scope, detail in spans:
        assert scope in [r.evidence for r in groups.confirmed]
        assert detail in [r.evidence for r in groups.unclear]


@pytest.mark.parametrize("base,join,option", [
    ("Our initial budget is ₹12,00,000", ", with ", "a possible additional ₹3,00,000 subject to management approval"),
    ("Initial budget is €85,000", " with ", "a possible additional €10,000 subject to board approval"),
])
def test_full_quote_funding(base, join, option):
    source = base + join + option + "."
    for label in [base, source]:
        raw = dict(confirmed=[dict(text=label, evidence=source, category="budget",
                                   kind="constraint", reason="Budget")], unclear=[], missing=[])
        groups = normalize_extraction(raw, source).requirements
        assert [r.evidence for r in groups.confirmed] == [base]
        assert [r.evidence for r in groups.unclear] == [option]


@pytest.mark.parametrize("label", ["but its rate limits have not been confirmed.", "Gateway rate limits"])
def test_single_open_detail(label):
    sentence = "We require integration with the gateway, but its rate limits have not been confirmed."
    future = "Additional modules may be introduced later depending on customer demand."
    raw = dict(confirmed=[], missing=[], unclear=[dict(
        text=label, evidence=label if label.startswith("but") else sentence,
        category="technical", kind="decision", reason="Limits unknown",
    )])
    groups = normalize_extraction(raw, sentence + " " + future).requirements
    assert len(groups.unclear) == 2
    assert future in [r.evidence for r in groups.unclear]
    assert len(groups.confirmed) == 1


def test_hyphenated_no_show_not_treated_as_negation():
    reporting = (
        "System Administrators need an exportable dashboard showing room utilization rates, "
        "peak booking hours, and no-show frequencies."
    )
    source = reporting + " Do not include online payments."
    verify(reporting, source)
    with pytest.raises(ContractValidationError):
        verify("Include online payments.", source)


def test_permission_may_vs_tentative_may():
    permission = "Only System Administrators may export raw audit logs containing personally identifiable information."
    tentative = "We may add audit log export later."
    source = permission + " " + tentative
    verify_semantic_support(permission, permission, "constraint", "confirmed", permission, "technical")
    with pytest.raises(ContractValidationError):
        verify_semantic_support(tentative, tentative, "deliverable", "confirmed", source, "functionality")


def test_cross_document_single_word_collision_stays_isolated():
    stack = (
        "The web application must be built with React and TypeScript on the frontend, "
        "FastAPI with Python 3.12 on the backend, and PostgreSQL."
    )
    exclusion = "Do not build native iOS or Android mobile applications."
    source = stack + " " + exclusion
    verify_semantic_support(stack, stack, "deliverable", "confirmed", source, "technical")
    with pytest.raises(ContractValidationError):
        verify_semantic_support(
            "Build native mobile applications.",
            exclusion,
            "deliverable",
            "confirmed",
            source,
            "technical",
        )
    with pytest.raises(ContractValidationError):
        verify_semantic_support("Include login.", "Include login. Do not include login.", "deliverable", "confirmed", "Include login. Do not include login.", "functionality")
