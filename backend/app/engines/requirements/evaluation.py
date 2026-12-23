"""Focused labelled evaluation helpers for the requirement engine."""

from app.schemas.models import AnalysisResult


def unsupported_confirmations(actual: AnalysisResult) -> list[str]:
    """Return confirmed requirement IDs without exact evidence in the source."""
    unsupported: list[str] = []
    for requirement in actual.requirements.confirmed:
        if not requirement.evidence or requirement.evidence not in actual.original_request:
            unsupported.append(requirement.id)
    return unsupported


def evaluate_group_counts(
    actual: AnalysisResult,
    expected_confirmed: int,
    expected_unclear: int,
    expected_missing: int,
) -> dict[str, int | bool]:
    counts = {
        "confirmed": len(actual.requirements.confirmed),
        "unclear": len(actual.requirements.unclear),
        "missing": len(actual.requirements.missing),
    }
    return {
        **counts,
        "confirmed_match": counts["confirmed"] == expected_confirmed,
        "unclear_match": counts["unclear"] == expected_unclear,
        "missing_match": counts["missing"] == expected_missing,
        "unsupported_confirmations": len(unsupported_confirmations(actual)),
    }
