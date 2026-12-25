"""Build the canonical structured project brief."""

from app.schemas.models import (
    AnalysisResult,
    RequirementGroups,
    BriefItem,
    BriefSection,
    ProjectBrief,
    SECTION_LABELS,
    SECTION_ORDER,
    SectionKey,
)

_CATEGORY_TO_SECTION: dict[str, SectionKey] = {
    "objective": "objective",
    "scope": "scope",
    "functionality": "features",
    "design": "design",
    "technical": "technical",
    "content": "content",
    "responsibility": "responsibilities",
    "timeline": "timeline",
    "budget": "budget",
    "constraint": "constraints",
    "acceptance": "acceptance",
    "deployment": "deployment",
    "other": "other",
}


def _section_for(category: str, kind: str) -> SectionKey:
    if kind == "exclusion":
        return "exclusions"
    return _CATEGORY_TO_SECTION[category]


def generate_project_brief(analysis: AnalysisResult | RequirementGroups) -> ProjectBrief:
    items_by_section: dict[SectionKey, list[BriefItem]] = {
        key: [] for key in SECTION_ORDER
    }
    indexes: dict[tuple[SectionKey, str], BriefItem] = {}

    groups = analysis.requirements if isinstance(analysis, AnalysisResult) else analysis
    for requirement in groups.confirmed:
        key = _section_for(requirement.category, requirement.kind)
        item_key = (key, requirement.text)
        existing = indexes.get(item_key)
        if existing is not None:
            existing.requirement_ids.append(requirement.id)
            continue

        item = BriefItem(text=requirement.text, requirement_ids=[requirement.id])
        indexes[item_key] = item
        items_by_section[key].append(item)

    return ProjectBrief(
        title="Project Brief",
        sections=[
            BriefSection(
                key=key,
                label=SECTION_LABELS[key],
                items=items_by_section[key],
            )
            for key in SECTION_ORDER
        ],
    )
