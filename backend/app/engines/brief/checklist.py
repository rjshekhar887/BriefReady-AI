"""Extract actionable deliverables from confirmed requirements."""

import re

from app.schemas.models import AnalysisResult, Deliverable, RequirementGroups


def _deduplication_key(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().casefold()


def generate_deliverables(analysis: AnalysisResult | RequirementGroups) -> list[Deliverable]:
    grouped: dict[str, tuple[str, list[str]]] = {}

    groups = analysis.requirements if isinstance(analysis, AnalysisResult) else analysis
    for requirement in groups.confirmed:
        if requirement.kind != "deliverable":
            continue

        key = _deduplication_key(requirement.text)
        if key in grouped:
            grouped[key][1].append(requirement.id)
        else:
            grouped[key] = (requirement.text, [requirement.id])

    return [
        Deliverable(
            id=f"DEL-{index:03d}",
            text=text,
            requirement_ids=requirement_ids,
        )
        for index, (text, requirement_ids) in enumerate(grouped.values(), start=1)
    ]
