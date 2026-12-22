"""Deterministic question-priority rubric and stable ordering."""

import re
from collections.abc import Iterable

from app.schemas.models import ClarificationQuestion, Requirement

_PRIORITY_RANK = {"high": 0, "medium": 1, "low": 2}
_OPTIONAL_TERMS = re.compile(r"\b(optional|minor|nonessential|nice[- ]to[- ]have)\b", re.I)
_CONFLICT_TERMS = re.compile(
    r"\b(conflict\w*|contradict\w*|incompatible|versus)\b|\bvs\.?\b",
    re.I,
)


def priority_for(requirement: Requirement) -> str:
    text = " ".join(
        part
        for part in (requirement.text, requirement.reason, requirement.evidence or "")
        if part
    )
    if _CONFLICT_TERMS.search(text):
        return "high"
    if _OPTIONAL_TERMS.search(text):
        return "low"

    if requirement.category in {
        "scope",
        "objective",
        "timeline",
        "budget",
        "acceptance",
        "functionality",
    }:
        return "high"

    if requirement.category == "technical":
        if re.search(
            r"\b(block(?:ing)?|payment|gateway|hosting|platform|database|"
            r"integration|deployment|infrastructure)\b",
            text,
            re.I,
        ):
            return "high"
        return "medium"

    if requirement.category == "deployment":
        return "high"

    if requirement.category == "responsibility":
        if re.search(
            r"\b(account|hosting)\b.{0,40}\b(owner(?:ship)?|own|provide|manage|maintain)\b"
            r"|\b(owner(?:ship)?|own|provide|manage|maintain)\b.{0,40}\b(account|hosting)\b",
            text,
            re.I,
        ):
            return "high"
        if re.search(r"\b(essential|owner(?:ship)?|critical|blocking)\b", text, re.I):
            return "high"
        return "medium"

    if requirement.category in {"design", "content", "constraint", "other"}:
        return "medium"

    return "medium"


def prioritize_questions(
    questions: Iterable[ClarificationQuestion],
) -> list[ClarificationQuestion]:
    return sorted(questions, key=lambda question: _PRIORITY_RANK[question.priority])
