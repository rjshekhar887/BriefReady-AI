"""Plain-text and Markdown formatting for generated brief outputs."""

from app.schemas.models import (
    BriefItem,
    ClarificationQuestion,
    Deliverable,
    ProjectBrief,
    SectionKey,
)

_BRIEF_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Objective", ("objective",)),
    ("Scope", ("scope",)),
    ("Features", ("features",)),
    ("Design", ("design",)),
    ("Technical requirements", ("technical",)),
    ("Content and responsibilities", ("content", "responsibilities")),
    ("Constraints and exclusions", ("constraints", "exclusions")),
    ("Timeline", ("timeline",)),
    ("Budget", ("budget",)),
    ("Deployment", ("deployment",)),
    ("Acceptance criteria", ("acceptance",)),
    ("Other confirmed information", ("other",)),
)


def _items_for(
    brief: ProjectBrief, keys: tuple[SectionKey, ...]
) -> list[BriefItem]:
    sections = {section.key: section for section in brief.sections}
    return [item for key in keys for item in sections[key].items]


def _render_items(items: list[BriefItem]) -> list[str]:
    if not items:
        return ["To be confirmed"]
    return [
        f"{item.text} (Requirements: {', '.join(item.requirement_ids)})"
        for item in items
    ]


def format_brief_markdown(brief: ProjectBrief) -> str:
    lines = [f"# {brief.title}"]
    for heading, section_keys in _BRIEF_GROUPS:
        lines.extend(["", f"## {heading}"])
        lines.extend(f"- {item}" for item in _render_items(_items_for(brief, section_keys)))
    return "\n".join(lines)


def format_brief_plain_text(brief: ProjectBrief) -> str:
    lines = [brief.title]
    for heading, section_keys in _BRIEF_GROUPS:
        lines.extend(["", heading])
        lines.extend(f"- {item}" for item in _render_items(_items_for(brief, section_keys)))
    return "\n".join(lines)


def format_deliverables(deliverables: list[Deliverable]) -> str:
    lines = ["Deliverables"]
    if not deliverables:
        return "\n".join([*lines, "- No confirmed deliverables."])
    lines.extend(
        f"- {item.text} (Requirements: {', '.join(item.requirement_ids)})"
        for item in deliverables
    )
    return "\n".join(lines)


def format_questions(questions: list[ClarificationQuestion]) -> str:
    lines = ["Clarification questions"]
    if not questions:
        return "\n".join([*lines, "- No clarification questions."])
    lines.extend(
        f"- [{item.priority.upper()}] {item.text} "
        f"(Requirements: {', '.join(item.requirement_ids)})"
        for item in questions
    )
    return "\n".join(lines)
