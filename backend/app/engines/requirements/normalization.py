"""Strict parsing and normalization of provider extraction output."""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.diagnostics import record
from app.core.errors import ContractValidationError
from app.core.validation import validate_analysis
from app.engines.requirements.evidence import (
    MissingConflictLabel,
    UnsupportedLabel,
    _content_tokens,
    expand_exclusion_evidence,
    verify_exact_evidence,
    verify_missing_evidence,
    verify_operational_gate_coverage,
    verify_semantic_support,
)
from app.schemas.models import AnalysisResult, Category, Kind, Requirement, RequirementGroups


class RawRequirement(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    id: str | None = None
    category: Category
    kind: Kind
    text: str = Field(min_length=1)
    evidence: str | None = None
    reason: str = Field(min_length=1)

    @model_validator(mode="after")
    def require_nonblank_text(self):
        if not self.text.strip() or not self.reason.strip():
            raise ValueError("Requirement text and reason must be nonblank")
        if self.evidence is not None and not self.evidence.strip():
            raise ValueError("Evidence must be nonempty or null")
        return self


class RawRequirementGroups(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    confirmed: list[RawRequirement]
    unclear: list[RawRequirement]
    missing: list[RawRequirement]


_TENTATIVE_SOURCE = re.compile(
    r"\b(?:might|may|could|optional|preferred|if feasible|if approved|not finalized|not yet finalized|under consideration)\b",
    re.I,
)
_EXCLUSION_SOURCE = re.compile(r"\b(?:do not|don't|exclude|excluded|out of scope|not include)\b", re.I)


def _repair_misgrouped_confirmations(parsed: RawRequirementGroups) -> None:
    """Safely coerce common model grouping mistakes before strict validation.

    Long requests contain many tentative and excluded clauses. If the provider
    places one of those clauses in ``confirmed``, deterministic normalization
    can preserve the source without spending all repair calls on an impossible
    semantic contract.
    """
    keep: list[RawRequirement] = []
    for item in parsed.confirmed:
        source = item.evidence or item.text
        if _TENTATIVE_SOURCE.search(source):
            item.kind = "decision"
            item.reason = "The source marks this feature as tentative or optional."
            parsed.unclear.append(item)
        elif _EXCLUSION_SOURCE.search(source) and item.kind != "exclusion":
            item.kind = "exclusion"
            item.text = source
            item.reason = "The source explicitly excludes this scope."
            keep.append(item)
        else:
            keep.append(item)
    parsed.confirmed[:] = keep


# Decompose only explicit scope with a separate, explicitly open decision.
# Source slices are always checked against the complete request below.
_SCOPE_AND_DETAILS = re.compile(
    r"(?:^|(?<=[.!?])\s+|\n\n)(?P<scope>(?:(?:we (?:need|require|must have|expect (?:the |our )?[\w -]{1,45} to provide)|(?:the [\w -]+ should be available|integrate)) [^,.;!?\n]{2,100}"
    r"|[^,.;!?\n]{2,100} (?:is|are) (?:mandatory|required|essential)))"
    r",?\s+(?:but|while|although|yet)\s+(?P<details>[^.!?;\n]{0,240}?"
    r"(?:(?:has|have) not (?:yet )?been (?:decided|finalized|defined|specified|confirmed)|we have not (?:yet )?defined [^.!?;\n]{2,160}"
    r"|(?:is|are|remain|remains) (?:undecided|unspecified|open|unconfirmed)))"
    r"(?=[.!?]|$)",
    re.IGNORECASE,
)


def _separate_requested_features(parsed: RawRequirementGroups, source: str) -> None:
    for match in _SCOPE_AND_DETAILS.finditer(source):
        scope, details = match["scope"], match["details"]
        if re.search(
            r"\b(?:no|not|maybe|optional|possible|future|to(?! provide\b)|if|without|fewer|less|unless|"
            r"approval|whether|depending|except|only|might|may|could|subject|pending)\b",
            scope,
            re.I,
        ):
            continue
        sentence = source[match.start("scope") : match.end("details")]
        # A label naming the requested scope alone may hide the open detail.
        for item in parsed.unclear:
            if (
                item.kind == "decision"
                and item.evidence in (sentence, sentence + ".", scope)
                and item.evidence in source
                and item.text.lower().rstrip(".") in scope.lower()
                and item.text.lower().rstrip(".") not in details.lower()
                and "conflict" not in item.reason.lower()
            ):
                item.text = item.evidence = details
                item.reason = "Details explicitly undecided."
        for item in parsed.unclear:
            if (
                item.kind == "decision" and item.evidence
                and item.evidence in source and item.evidence.rstrip(".") in sentence
                and item.text.rstrip(".") == item.evidence.rstrip(".")
                and item.text.rstrip(".") == "but " + details
            ):
                item.text = item.evidence = details
            if (
                item.text.rstrip(".") == details
                and item.evidence in (sentence, sentence + ".")
                and item.evidence in source
            ):
                item.evidence = details
        atoms = ((scope, "confirmed", "deliverable"), (details, "unclear", "decision"))
        # Split whole-sentence labels without altering any other claim.
        for name in ("confirmed", "unclear"):
            for item in getattr(parsed, name):
                if (
                    item.evidence in (sentence, sentence + ".")
                    and item.evidence in source
                    and item.text.removesuffix(".") == sentence
                    and item.kind != "exclusion"
                ):
                    item.text = item.evidence = scope if name == "confirmed" else details
                    if name == "confirmed":
                        item.kind = "deliverable"
                    record("split_details")
        for span, group, kind in atoms:
            items = getattr(parsed, group)
            # A contextual label can include the integration name from scope.
            if group == "unclear":
                subject = re.split(r"\s+(?:has|have|is|are|remain|remains)\s+", details, maxsplit=1)[0]
                words = _content_tokens(subject.lower()) - {"its", "the"}
                if len(words) >= 2 and any(
                    item.evidence in (sentence, sentence + ".")
                    and words <= _content_tokens(item.text.lower())
                    and _content_tokens(item.text.lower()) <= _content_tokens(sentence.lower())
                    and item.kind == "decision"
                    for item in items
                ):
                    continue
            if any(
                item.evidence
                and (span in item.evidence or item.evidence.rstrip(".") in span)
                and item.kind != "exclusion"
                and item.text.lower().rstrip(".") in span.lower()
                for item in items
            ):
                continue
            # Do not override another classification of the same feature.
            if group == "confirmed" and any(
                scope.lower() in item.text.lower() for item in parsed.unclear
            ):
                continue
            items.append(
                RawRequirement(
                    category="functionality",
                    kind=kind,
                    text=span,
                    evidence=span,
                    reason="Explicit scope."
                    if group == "confirmed"
                    else "Details explicitly undecided.",
                )
            )
            record("split_details")


_EXPLICIT_EXCLUSION = re.compile(
    r"(?:^|(?<=[.!?])\s+)(?P<quote>(?:do not include|exclude) "
    r"(?P<subject>[\w -]{2,90})(?:[.!]|$))",
    re.IGNORECASE,
)


def _retain_unopposed_exclusions(parsed: RawRequirementGroups, source: str) -> None:
    """Recover only standalone, unqualified directives with no competing mentions."""
    for match in _EXPLICIT_EXCLUSION.finditer(source):
        quote = match["quote"]
        if any(
            i.evidence and (quote in i.evidence or i.evidence in quote)
            for i in parsed.confirmed + parsed.unclear
        ):
            continue
        subject = match["subject"]
        if re.search(
            r"\b(if|until|unless|when|except|but|without|depending|only|yet|for now)\b",
            subject,
            re.I,
        ):
            continue
        tokens = _content_tokens(subject.lower())
        rest = source[: match.start("quote")] + " " + source[match.end("quote") :]
        if not tokens or tokens & _content_tokens(rest.lower()):
            continue
        parsed.confirmed.append(
            RawRequirement(
                category="scope",
                kind="exclusion",
                text=quote,
                evidence=quote,
                reason="Explicit exclusion in the request.",
            )
        )
        record("retained_exclusion")


class ItemFailures(ContractValidationError):
    """Keep accepted items private until replacement items pass full validation."""

    def __init__(self, failures, accepted):
        super().__init__(str(failures[0][0]))
        self.field_path = failures[0][0].field_path
        self.failures = failures
        self.accepted = accepted


def _remove_echoes(decisions: list[Requirement]) -> None:
    """Keep the verified source decision when a fallback also paraphrases it."""
    exact = {r.text.rstrip(".") for r in decisions if r.text == r.evidence}
    full_conflicts = {
        r.evidence for r in decisions if r.text == f"Conflict — {r.evidence}"
    }

    def echo(r: Requirement) -> bool:
        quote = r.evidence
        if not quote or r.kind != "decision":
            return False
        if quote in full_conflicts and r.text.startswith("Conflict — "):
            subject = r.text.removeprefix("Conflict — ")
            return subject != quote and quote.startswith((subject + " ", subject + "."))
        pair = _SCOPE_AND_DETAILS.fullmatch(quote.removesuffix("."))
        if not pair or pair["details"] not in exact:
            return False
        label = re.sub(r" needs? confirmation[.]?$", "", r.text.lower())
        return bool(
            label != r.text.lower()
            and _content_tokens(pair["details"]) & _content_tokens(label)
            and _content_tokens(label) <= _content_tokens(quote)
        )

    unique = [r for r in decisions if not echo(r)]
    if len(unique) != len(decisions):
        decisions[:] = unique
        record("duplicate_decision")


_FUNDING = re.compile(
    r"(?:^|(?<=[.!?])\s+)(?P<base>(?:our |the )?(?:initial |base )?budget is "
    r"(?P<amount>[₹£€$]\d+(?:,\d+)*)),? with (?P<option>(?:a )?(?:possible|potential) "
    r"additional [₹£€$]\d+(?:,\d+)* subject to [\w -]{1,60}approval)\.(?=\s|$)",
    re.I,
)


def _split_funding(parsed: RawRequirementGroups, source: str) -> None:
    """Separate a quoted base amount from a separately contingent increase."""
    for match in _FUNDING.finditer(source):
        base, option = match["base"], match["option"]
        sentence = match[0].strip().rstrip(".")
        for item in parsed.confirmed:
            if (
                item.kind != "constraint" or not item.evidence or item.evidence not in source
                or item.evidence.rstrip(".") != sentence
            ):
                continue
            label = item.text.rstrip(".")
            if label == sentence or (match["amount"] in label and label in base):
                item.text = item.evidence = base
                item.reason = "Explicit base budget."
                if not any(
                    r.evidence and option in r.evidence and r.evidence in source
                    for r in parsed.unclear
                ):
                    parsed.unclear.append(RawRequirement(
                        category="budget", kind="decision", text=option, evidence=option,
                        reason="Additional funding requires approval.",
                    ))
                record("split_details")


def normalize_extraction(raw: dict, original_request: str) -> AnalysisResult:
    parsed = RawRequirementGroups.model_validate(raw)
    _repair_misgrouped_confirmations(parsed)
    # Retain explicitly contingent future additions omitted during extraction.
    for match in re.finditer(
        r"(?:^|(?<=[.!?])\s+)(Additional [\w -]{2,75} may be (?:introduced|added) "
        r"later depending on [\w -]{2,75}\.)", original_request, re.I,
    ):
        option = match[1]
        if not any(
            r.evidence and (option in r.evidence or r.evidence in option)
            for r in parsed.unclear + parsed.confirmed
        ):
            parsed.unclear.append(RawRequirement(
                category="scope", kind="decision", text=option, evidence=option,
                reason="Future addition depends on an explicit condition.",
            ))
    _split_funding(parsed, original_request)
    _separate_requested_features(parsed, original_request)
    _retain_unopposed_exclusions(parsed, original_request)

    normalized: dict[str, list[Requirement]] = {
        "confirmed": [],
        "unclear": [],
        "missing": [],
    }
    failures = []
    next_id = 1
    seen: set[tuple[str, str, str, str | None]] = set()

    for group_name in ("confirmed", "unclear", "missing"):
        for index, item in enumerate(getattr(parsed, group_name)):
            evidence = item.evidence
            text = item.text
            try:
                if group_name == "missing":
                    verify_missing_evidence(evidence)
                    if item.kind == "exclusion":
                        if any(
                            r.kind == "exclusion"
                            and r.text.casefold().rstrip(".") == text.casefold().rstrip(".")
                            for r in normalized["confirmed"]
                        ):
                            record("duplicate_exclusion")
                            continue
                        raise ContractValidationError(
                            "An exclusion needs a verified negative source quote"
                        )
                else:
                    if item.kind == "exclusion":
                        evidence = expand_exclusion_evidence(original_request, evidence)
                    verify_exact_evidence(original_request, evidence, item.kind)
                    args = (evidence or "", item.kind, group_name, original_request, item.category)
                    try:
                        verify_semantic_support(text, *args)
                    except UnsupportedLabel:
                        # A short, explicitly tentative quote can stand as its
                        # own label. Never preserve the unsupported explanation.
                        if (
                            group_name != "unclear"
                            or not evidence
                            or len(evidence) > 320
                            or not re.search(
                                r"\b(?:might|considering|undecided|optional|not (?:yet )?been (?:decided|finalized))\b",
                                evidence,
                                re.I,
                            )
                            or not (
                                _content_tokens(text.lower()) & _content_tokens(evidence.lower())
                            )
                            or re.search(r"[.!?]\s+\w", evidence)
                        ):
                            raise
                        text = evidence
                        verify_semantic_support(text, *args)
                        item.reason = "The source explicitly leaves this decision open."
                        record("quoted_decision")
                    except MissingConflictLabel:
                        text = f"Conflict — {text}"
                        verify_semantic_support(text, *args)
                        record("conflict_label")
            except ContractValidationError as exc:
                exc.field_path = f"{group_name}.{index}"
                failures.append((exc, item))
                continue

            evidence_key = evidence.rstrip(" .,") if evidence else None
            duplicate_key = (
                " ".join(text.lower().split()).rstrip(" .,"),
                item.category,
                item.kind,
                evidence_key,
            )
            if duplicate_key in seen:
                continue
            seen.add(duplicate_key)

            requirement = Requirement(
                id=f"REQ-{next_id:03d}",
                category=item.category,
                kind=item.kind,
                text=text,
                evidence=evidence,
                reason=item.reason,
            )
            normalized[group_name].append(requirement)
            next_id += 1

    if failures:
        raise ItemFailures(failures, normalized)

    verify_operational_gate_coverage(original_request, normalized["confirmed"])
    _remove_echoes(normalized["unclear"])
    for index, requirement in enumerate(
        normalized["confirmed"] + normalized["unclear"] + normalized["missing"], 1
    ):
        requirement.id = f"REQ-{index:03d}"

    result = AnalysisResult(
        original_request=original_request,
        requirements=RequirementGroups(
            confirmed=normalized["confirmed"],
            unclear=normalized["unclear"],
            missing=normalized["missing"],
        ),
    )
    validate_analysis(result, original_request)
    return result
