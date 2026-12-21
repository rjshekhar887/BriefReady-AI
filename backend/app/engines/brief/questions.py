"""Create contextual, deterministic clarification questions."""

import re
from collections.abc import Iterable

from app.engines.brief.prioritizer import priority_for, prioritize_questions
from app.schemas.models import (
    AnalysisResult,
    ClarificationQuestion,
    Requirement,
)

_CONFLICT_TERMS = re.compile(
    r"\b(conflict\w*|contradict\w*|incompatible|versus)\b|\bvs\.?\b",
    re.I,
)
_PAGE_NUMBER = re.compile(r"\b(\d+)\s+pages?\b", re.I)
_WORD_NUMBERS = {
    "one": "1",
    "two": "2",
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
    "ten": "10",
}
_WORD_PAGE_NUMBER = re.compile(
    r"\b(one|two|three|four|five|six|seven|eight|nine|ten)\s+pages?\b",
    re.I,
)


def _source_text(requirement: Requirement) -> str:
    return " ".join(
        part
        for part in (requirement.text, requirement.reason, requirement.evidence or "")
        if part
    )


def _is_conflict(requirement: Requirement) -> bool:
    return bool(_CONFLICT_TERMS.search(_source_text(requirement)))


def _page_counts(text: str) -> list[str]:
    matches = [match.group(1) for match in _PAGE_NUMBER.finditer(text)]
    matches.extend(
        _WORD_NUMBERS[match.group(1).casefold()]
        for match in _WORD_PAGE_NUMBER.finditer(text)
    )
    return list(dict.fromkeys(matches))


def _question_text(requirement: Requirement) -> str:
    text = _source_text(requirement)
    lowered = text.casefold()

    if _is_conflict(requirement):
        if "page" in lowered:
            counts = _page_counts(text)
            if len(counts) >= 2:
                return (
                    f"Should the website contain {counts[0]} pages "
                    f"or {counts[1]} pages?"
                )
            return "Which page count should be used?"
        return f"Which option should take precedence for {requirement.text.rstrip(' .?')}?"

    if requirement.category == "design" and (
        "modern" in lowered or "visual style" in lowered or "style" in lowered
    ):
        return "What visual style or reference should the website follow?"
    if requirement.category == "timeline":
        return "What is the exact delivery deadline?"
    if requirement.category == "budget":
        return "What is the project budget?"
    if requirement.category == "scope" and re.search(
        r"\b(pages?|screens?)\b", lowered
    ):
        return "Which pages are required?"
    if requirement.category == "technical" and "payment" in lowered and (
        "gateway" in lowered or "provider" in lowered or "select" in lowered
    ):
        return "Which payment gateway should be used?"
    if requirement.category == "functionality" and "dashboard" in lowered:
        return "What should the admin dashboard support?"
    if requirement.category == "responsibility" and re.search(
        r"\b(content|copy|text|image|asset)\b", lowered
    ):
        return "Who is responsible for supplying content?"
    if requirement.category == "acceptance":
        return "What acceptance criteria will define completion?"
    if requirement.category == "deployment":
        return "Where should the project be deployed?"

    subject = _subject(requirement.text)
    templates = {
        "objective": f"What is the primary objective of {subject}?",
        "scope": f"What is included in the scope of {subject}?",
        "functionality": f"What functionality is required for {subject}?",
        "design": f"What design choices should be used for {subject}?",
        "technical": f"Which technical approach should be used for {subject}?",
        "content": f"What content should be included for {subject}?",
        "responsibility": f"Who will be responsible for {subject}?",
        "timeline": "What is the exact delivery deadline?",
        "budget": "What is the project budget?",
        "constraint": f"What constraints must {subject} meet?",
        "acceptance": "What acceptance criteria will define completion?",
        "deployment": "Where should the project be deployed?",
        "other": f"Could you clarify {subject}?",
    }
    return templates[requirement.category]


def _subject(text: str) -> str:
    subject = re.sub(
        r"^(?:confirm|define|specify|select|choose|resolve|provide|identify)\s+",
        "",
        text.strip(),
        flags=re.I,
    )
    subject = re.sub(r"^(?:the|a|an)\s+", "", subject, flags=re.I)
    subject = subject.rstrip(" .?!")
    return subject or "this project"


def _topic(requirement: Requirement) -> str:
    text = _source_text(requirement).casefold()
    if _is_conflict(requirement):
        return f"conflict:{requirement.id}"
    if requirement.category == "budget" or re.search(
        r"\b(budget|cost|price|spend)\b", text
    ):
        return "budget"
    if requirement.category == "timeline" or re.search(
        r"\b(deadline|delivery date|due date|deliver by|asap)\b", text
    ):
        return "delivery-deadline"
    if re.search(r"\b(page|pages|screen|screens)\b", text):
        return "required-pages"
    if "payment" in text and re.search(r"\b(gateway|provider|processor)\b", text):
        return "payment-gateway"
    if "dashboard" in text and re.search(
        r"\b(support|functionality|capabilit|manage|define|specify)\w*\b", text
    ):
        return "dashboard-capabilities"
    if "dashboard" in text:
        return "dashboard-deliverable"
    if requirement.category == "design" or re.search(
        r"\b(visual style|design style|colour palette|color palette|reference)\b", text
    ):
        return "visual-style"
    if requirement.category == "acceptance":
        return "acceptance-criteria"
    if requirement.category == "responsibility" and re.search(
        r"\b(content|copy|text|image|asset)\b", text
    ):
        return "content-responsibility"
    if requirement.category == "deployment":
        return "deployment"
    normalized_text = re.sub(r"\s+", " ", requirement.text).strip().casefold()
    return f"{requirement.category}:{normalized_text}"


def _already_confirmed(
    requirement: Requirement, confirmed: Iterable[Requirement]
) -> bool:
    topic = _topic(requirement)
    if topic.startswith("conflict:"):
        return False
    return any(_topic(item) == topic for item in confirmed)


def generate_clarification_questions(
    analysis: AnalysisResult,
) -> list[ClarificationQuestion]:
    groups = analysis.requirements
    confirmed = groups.confirmed
    unresolved = groups.unclear + groups.missing
    grouped: dict[str, tuple[str, str, list[str]]] = {}

    for requirement in unresolved:
        if _already_confirmed(requirement, confirmed):
            continue

        text = _question_text(requirement)
        key = re.sub(r"\s+", " ", text).strip().casefold()
        priority = priority_for(requirement)
        if key in grouped:
            existing_text, existing_priority, references = grouped[key]
            references.append(requirement.id)
            if priority_for_value(priority) < priority_for_value(existing_priority):
                grouped[key] = (existing_text, priority, references)
        else:
            grouped[key] = (text, priority, [requirement.id])

    questions = [
        ClarificationQuestion(
            id=f"Q-{index:03d}",
            text=text,
            priority=priority,
            requirement_ids=references,
        )
        for index, (text, priority, references) in enumerate(grouped.values(), start=1)
    ]
    ordered = prioritize_questions(questions)
    return [
        question.model_copy(update={"id": f"Q-{index:03d}"})
        for index, question in enumerate(ordered, start=1)
    ]


def priority_for_value(priority: str) -> int:
    return {"high": 0, "medium": 1, "low": 2}[priority]
