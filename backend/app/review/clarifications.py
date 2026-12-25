"""Conservative, offline decision rules. Never execute or re-prompt with answers."""
import re
from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field

from app.engines.brief.questions import (
    _EXCLUDED_FEATURES, _decision_dimension, _is_conflict, _page_counts,
    generate_clarification_questions,
)
from app.engines.requirements.evidence import (
    _NEGATION_CUE, _PROMPT_INJECTION_CUE, _content_tokens,
)
from app.schemas.models import (
    AnalysisResult, ClarificationQuestion, ContractModel, Kind, NonBlank, Requirement,
    RequirementGroups,
)


class Answer(ContractModel):
    question_id: Annotated[NonBlank, Field(max_length=64)]
    answer: Annotated[NonBlank, Field(max_length=1000)]


class Decision(ClarificationQuestion):
    answer: str | None = None
    source: Literal["client_answer"] = "client_answer"
    status: Literal["unanswered", "unresolved", "conflict", "resolved"] = "unanswered"
    explanation: str = "Awaiting a client decision."
    conflict_ids: list[str] = []


UNCERTAIN = re.compile(
    r"\?|\b(maybe|possibly|might|could|would|perhaps|if|unless|depending|pending|"
    r"subject to|undecided|unsure|unconfirmed|unclear|tbc|tbd|unknown|later|"
    r"optional|probably|consider|but|or|except|tentative|around|roughly|about|"
    r"not sure|not decided|not finalized|not confirmed|yet|may(?!\s+\d))\b", re.I,
)
INCLUDE = re.compile(r"^(?:yes[,!]?\s+)?(?:please\s+)?(?:include|add|implement|build|enable|require|use|support)\s+", re.I)
EXCLUDE = re.compile(r"^(?:no,?\s+)?(?:exclude|omit|remove|disable|do not include|don't include|no)\s+", re.I)
PLATFORM = r"(?:aws|azure|gcp|google cloud|vercel|render|netlify|digitalocean|shared hosting|client hosting)"
OWNER = r"(?:(?:the |our )?(?:client|college|customer|developer|agency|vendor|team|university|company)(?: team)?|we)"
HOSTING = rf"{OWNER} (?:will |shall )?(?:provide|manage|own|maintain|handle|pay for|host)(?: and (?:provide|manage|own|maintain|pay for))? (?:the |our )?(?:{PLATFORM} )?(?:hosting(?: account| infrastructure)?|account|website|site|project)(?: on {PLATFORM})?"
MONEY = r"(?:₹|\$|€|£|INR|USD|EUR|GBP)\s*\d+(?:,\d{2,3})*(?:\.\d{1,2})?"
GENERIC = _content_tokens("yes please initial first release version launch phase v1 mvp final finalized finalization confirmation tracking feature functionality requested based")


def questions_for(base: AnalysisResult) -> list[Decision]:
    items = {r.id: r for r in base.requirements.unclear + base.requirements.missing}
    decisions = []
    for q in generate_clarification_questions(base):
        item = items[q.requirement_ids[0]]
        text = q.text
        if item.category in {"scope", "functionality"} and not _is_conflict(item) and re.search(
            r"\b(might|maybe|optional|possibly|undecided|not (?:been )?finalized)\b", item.evidence or "", re.I
        ):
            subject = re.sub(r"\s+(?:needs?|requires?) (?:finalization|confirmation).*", "", item.text, flags=re.I)
            text = f"Should we include {subject.rstrip('.?')} in the initial release?"
        decisions.append(Decision(**{**q.model_dump(), "text": text}))
    return decisions


def topic(text: str) -> set[str]:
    words = _content_tokens(text.lower()) - GENERIC
    for name, pattern in _EXCLUDED_FEATURES.items():
        if pattern.search(text):
            words.add(name)
    return words


def conflicts(answer: str, confirmed: list[Requirement]) -> list[str]:
    """Reject scope reversals before trying any positive decision rule."""
    negative = bool(EXCLUDE.match(answer))
    targets = topic(answer)
    ids = []
    for r in confirmed:
        shared = targets & topic(r.text)
        if shared and (r.kind == "exclusion") != negative:
            ids.append(r.id)
        elif r.category == "budget" and re.search(MONEY, answer, re.I):
            if re.search(MONEY, answer, re.I)[0] not in r.text:
                ids.append(r.id)
        elif r.category == "timeline" and re.search(r"\b(deadline|deliver by|due by)\b", answer, re.I):
            ids.append(r.id)
    return ids


def concrete_date(value: str) -> bool:
    value = re.sub(r"^(?:deadline|deliver by|due by|delivery date|by)(?: is|:)?\s+", "", value, flags=re.I)
    for fmt in ("%Y-%m-%d", "%B %d %Y", "%b %d %Y", "%d %B %Y", "%d %b %Y"):
        try:
            datetime.strptime(value.replace(",", ""), fmt)
            return True
        except ValueError:
            continue
    return False


def classify(item: Requirement, question: Decision, value: str) -> Kind | None:
    """Accept only whole, concrete statements. A matching keyword alone is insufficient."""
    dimension = _decision_dimension(item)
    if (_is_conflict(item) and "page" in question.text.lower()) or dimension == "scope.page_count":
        if re.fullmatch(r"(?:use |include |build )?[1-9]\d{0,3} pages?", value, re.I):
            counts = _page_counts(item.evidence or "")
            if not counts or _page_counts(value)[0] in counts:
                return "constraint"
        return None
    if item.category in {"functionality", "scope"} and (item.evidence or item.kind == "deliverable"):
        directive = EXCLUDE.match(value) or INCLUDE.match(value)
        if not directive:
            return None
        subject = value[directive.end():]
        if _NEGATION_CUE.search(subject) or re.search(r"\b(?:and|instead|also|plus)\b|[,;]", subject, re.I):
            return None
        terms = topic(subject)
        supported = topic(item.text) | topic(item.evidence or "")
        if (terms and terms <= supported and terms & topic(item.text)
                and (topic(item.text) & topic(item.evidence or item.text)) <= terms
                and not re.search(r"\b(?:without|never|not|instead|cancel|avoid|defer)\b|[.!]", subject, re.I)):

            return "exclusion" if EXCLUDE.match(value) else "deliverable"
        return None
    if _NEGATION_CUE.search(value):
        return None
    if dimension == "budget.amount" or (item.category == "budget" and _is_conflict(item)):
        if re.fullmatch(rf"(?:(?:our |the )?(?:maximum |project )?budget(?: is|:)? )?{MONEY}", value, re.I):
            return "constraint"
    if dimension == "timeline.deadline" or (item.category == "timeline" and _is_conflict(item)):
        if concrete_date(value):
            return "constraint"
    if "hosting" in question.text.lower() or dimension.startswith("deployment."):
        owner = re.fullmatch(HOSTING, value, re.I)
        platform = re.search(rf"\b{PLATFORM}\b", value, re.I)
        if "who" in question.text.lower():
            return "decision" if owner and re.search("hosting|account|host ", value, re.I) else None
        if (owner and platform) or re.fullmatch(rf"(?:(?:deploy|host|use)(?: it| the project)?(?: on| to)? )?{PLATFORM}", value, re.I):
            return "decision"
    if dimension == "payment.gateway" and re.fullmatch(r"(?:use )?(?:Stripe|PayPal|Razorpay|Adyen|Braintree|Square)", value, re.I):
        return "decision"
    if dimension.startswith("responsibility.content") and re.fullmatch(
        rf"{OWNER} will (?:supply|provide|write) (?:the |all )?(?:website )?(?:text|copy|images|content|graphics)", value, re.I
    ):
        if dimension.endswith("images") and not re.search("images|graphics", value, re.I):
            return None
        if dimension.endswith("text") and not re.search("text|copy", value, re.I):
            return None
        return "decision"
    if dimension.startswith("design.") and re.fullmatch(
        r"(?:use )?(?:a )?(?:minimalist|modern|classic|flat|blue|red|green|white|black|navy|teal)(?: and (?:white|black|blue))?(?: style| palette| design)?", value, re.I
    ):
        return "decision"
    return None


def resolve(base: AnalysisResult, answers: dict[str, str]) -> tuple[RequirementGroups, list[Decision]]:
    decisions = questions_for(base)
    if answers.keys() - {q.id for q in decisions}:
        raise ValueError("Unknown question")
    groups = base.requirements.model_copy(deep=True)
    open_items = {r.id: r for r in groups.unclear + groups.missing}
    resolved: dict[str, Requirement] = {}
    for q in decisions:
        if q.id not in answers:
            continue
        q.answer = answers[q.id]
        value = q.answer.strip().removesuffix(".").strip()
        items = [open_items[rid] for rid in q.requirement_ids]
        q.status = "unresolved"
        q.explanation = "Give one explicit, unconditional decision about the question. Include the subject and action."
        if not value or _PROMPT_INJECTION_CUE.search(value):
            continue
        q.conflict_ids = conflicts(value, groups.confirmed)
        opposite = re.search(r"\b(include|add|enable)\b", value, re.I) and re.search(
            r"\b(exclude|omit|remove|disable|do not|don't|never)\b", value, re.I)
        if q.conflict_ids or (opposite and not re.fullmatch(r"do not include [^,.!;]+", value, re.I)):
            q.status = "conflict"
            q.explanation = "Check the answer against existing commitments or opposing instructions before changing scope."
            continue
        if UNCERTAIN.search(value):
            q.explanation = "The answer introduces a condition or another choice. Confirm one final option."
            continue
        kinds = [classify(item, q, value) for item in items]
        if not all(kinds):
            continue
        q.status = "resolved"
        q.explanation = "Explicit client decision recorded separately from the original request."
        for item, kind in zip(items, kinds):
            statement = value
            if kind in ("decision", "constraint") and len(value.split()) <= 3:
                statement = f"{item.category.capitalize()} — {value}"
            resolved[item.id] = item.model_copy(update={
                "text": statement, "kind": kind,
                "reason": f"Confirmed by client answer {q.id}.",
            })
    groups.confirmed.extend(resolved.values())
    groups.unclear = [r for r in groups.unclear if r.id not in resolved]
    groups.missing = [r for r in groups.missing if r.id not in resolved]
    return groups, decisions
