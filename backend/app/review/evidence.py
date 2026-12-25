"""Trace the immutable source. Offsets count Unicode code points, end exclusive."""
import re
from typing import Literal

from app.engines.requirements.evidence import verify_exact_evidence
from app.schemas.models import AnalysisResult, ContractModel, Requirement


class Span(ContractModel):
    start: int
    end: int


class Trace(ContractModel):
    requirement_id: str
    source: Literal["original_request"] = "original_request"
    status: Literal["exact", "missing", "ambiguous", "unavailable"]
    spans: list[Span]
    occurrences: int


def locate(source: str, item: Requirement) -> Trace:
    quote = item.evidence
    result = Trace(requirement_id=item.id, status="missing", spans=[], occurrences=0)
    if quote is None:
        return result
    if not quote.strip() or quote not in source:
        result.status = "unavailable"
        return result
    verify_exact_evidence(source, quote, item.kind)
    # Lookahead counts overlapping occurrences too. Do not assign candidates.
    matches = list(re.finditer(f"(?={re.escape(quote)})", source))
    result.occurrences = len(matches)
    if len(matches) != 1:
        result.status = "ambiguous"
        return result
    result.status = "exact"
    start = matches[0].start()
    # Partition a multi-sentence quote without dropping any separators.
    ends = [m.end() for m in re.finditer(r"(?<=[.!?])\s+|\r?\n+", quote)]
    for end in [*ends, len(quote)]:
        stop = matches[0].start() + end
        if stop > start:
            result.spans.append(Span(start=start, end=stop))
        start = stop
    return result


def trace_analysis(base: AnalysisResult) -> list[Trace]:
    groups = base.requirements
    return [locate(base.original_request, r)
            for r in groups.confirmed + groups.unclear + groups.missing]
