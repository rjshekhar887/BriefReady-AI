"""One deduction per actionable decision, independent of draft edits."""

import re
from typing import Literal

from app.engines.brief.questions import _is_conflict
from app.review.clarifications import Decision
from app.schemas.models import ContractModel, RequirementGroups

Severity = Literal["critical", "high", "moderate", "minor"]
WEIGHTS = {"critical": 16, "high": 6, "moderate": 3, "minor": 1}
IMPACT = {
    "budget": "A spending limit sets the boundary for scope trade-offs.",
    "timeline": "Scheduling depends on a specific delivery target.",
    "deployment": "Deployment requires an agreed target and access.",
    "responsibility": "An owner must supply the required resources.",
    "acceptance": "Both sides need a testable definition of completion.",
    "technical": "The choice affects implementation and integration.",
    "design": "A concrete reference makes design sign-off easier.",
    "content": "The team needs agreed materials to complete the work.",
}


class Risk(ContractModel):
    title: str
    severity: Severity
    weight: int
    status: Literal["open", "conflict"]
    explanation: str
    impact: str
    action: str
    requirement_ids: list[str]
    question_id: str | None


class Assessment(ContractModel):
    score: int | None
    blockers: int
    risks: list[Risk]


def assess(groups: RequirementGroups, decisions: list[Decision]) -> Assessment:
    open_items = {r.id: r for r in groups.unclear + groups.missing}
    risks = []
    for q in decisions:
        if q.status == "resolved":
            continue
        items = [open_items[rid] for rid in q.requirement_ids]
        primary = items[0]
        conflict = q.status == "conflict" or any(_is_conflict(r) for r in items)
        blocker = any(
            re.search(
                r"\b(?:blocking|blocker|cannot (?:start|proceed)|must resolve|prerequisite)\b",
                re.sub(
                    r"\b(?:non[- ]|not (?:a )?|no )(?:blocking|blocker|prerequisite)\b",
                    "",
                    r.text + " " + r.reason,
                    flags=re.IGNORECASE,
                ),
                re.IGNORECASE,
            )
            for r in items
        )
        severity = (
            "critical"
            if blocker or conflict
            else {
                "high": "high",
                "medium": "moderate",
                "low": "minor",
            }[q.priority]
        )
        risks.append(
            Risk(
                title=primary.text,
                severity=severity,
                weight=WEIGHTS[severity],
                status="conflict" if conflict else "open",
                explanation=q.explanation if q.answer else primary.reason,
                impact="Opposing instructions prevent a single agreed scope."
                if conflict
                else IMPACT.get(
                    primary.category, "This choice determines what the team commits to build."
                ),
                action=q.text,
                requirement_ids=list(dict.fromkeys(q.requirement_ids + q.conflict_ids)),
                question_id=q.id,
            )
        )
    if not any(r.kind == "deliverable" for r in groups.confirmed) and not any(
        open_items[rid].category in ("objective", "scope", "functionality")
        for q in decisions
        if q.status != "resolved"
        for rid in q.requirement_ids
    ):
        risks.append(
            Risk(
                title="No confirmed deliverable",
                severity="critical",
                weight=WEIGHTS["critical"],
                status="open",
                explanation="No actionable output was extracted.",
                impact="There is no agreed output to build.",
                action="Specify what should be delivered and analyze the updated request.",
                requirement_ids=[],
                question_id=None,
            )
        )
    risks.sort(key=lambda r: -r.weight)
    weight = sum(r.weight for r in risks)
    return Assessment(
        score=round(2500 / (25 + weight)) if (groups.confirmed or open_items) else None,
        blockers=sum(r.severity == "critical" for r in risks),
        risks=risks,
    )
