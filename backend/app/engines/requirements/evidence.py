"""Deterministic evidence integrity and conservative semantic checks."""

import re
from collections.abc import Iterator

from app.core.errors import ContractValidationError


_TOKEN_PATTERN = re.compile(r"[a-z0-9]+(?:'[a-z]+)?", re.IGNORECASE)
_OPERATIONAL_UNTIL_GATE = re.compile(
    r"\b(?:do not|does not|must not|should not|never|cannot|can['’]t)\s+"
    r"(?P<action>be marked|confirm|finalize|submit|send|publish|release|complete|approve|"
    r"process|book|dispatch|notify|transfer|charge|refund)\b"
    r"(?P<object>[^.;!?]*?)\s+until\s+(?P<condition>[^.;!?]+)",
    re.IGNORECASE,
)
_CLAUSE_BOUNDARY = re.compile(
    r"\s+(?=with (?:a )?(?:possible|potential) additional\s+[€$£₹0-9])|,\s+(?=with (?:a )?(?:possible |potential )?additional\b)|[.!?;]+|\b(?:but|however|yet|although|whereas|while)\b",
    re.IGNORECASE,
)
_NUMBER_WORDS = {
    "zero": "0",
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
    "eleven": "11",
    "twelve": "12",
    "thirteen": "13",
    "fourteen": "14",
    "fifteen": "15",
    "sixteen": "16",
    "seventeen": "17",
    "eighteen": "18",
    "nineteen": "19",
    "twenty": "20",
}
_NONCONTENT_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "been", "being", "by", "for",
    "from", "has", "have", "in", "into", "is", "it", "its", "of", "on", "or",
    "the", "their", "this", "those", "to", "was", "were", "will", "with",
    "would", "should", "could", "may", "might", "must", "can", "cannot", "able",
    "do", "does", "did", "not", "no", "never", "without", "exclude", "excluding",
    "excluded", "avoid", "unnecessary", "include", "including", "implement",
    "build", "create", "develop", "add", "make", "use", "provide", "supplies",
    "supply", "deliver", "support", "collect", "require", "required", "needed",
    "need", "maybe", "perhaps", "possibly", "potentially", "optional",
    "optionally", "if", "unless", "when", "while", "depending", "subject",
    "later", "future", "consider", "considering", "suggest", "suggested", "proposed", "propose",
    "confirm", "define", "specify", "resolve", "conflicting", "conflict",
    "versus", "exact", "whether", "clarify", "decision", "decide", "count",
    "counts", "actually", "instead", "rather", "change", "changed", "update",
    "updated", "correction", "all", "any", "some", "other", "more", "less",
    "than", "up", "out", "outside", "scope", "part", "project", "only", "also",
    "then", "there", "here", "not", "after", "yet",
    "we", "our", "us", "you", "your", "they", "them", "my", "me",
}
_CONFLICT_METALANGUAGE_WORDS = {
    "both", "contradict", "contradictory", "contradiction", "contradicts",
    "inconsistent", "stating", "state", "stated", "uncertain", "unclear",
    "unresolved", "vs", "discrepancy",
}
_UNCLEAR_METALANGUAGE_WORDS = {
    "clarification", "confirmation", "confirmed", "they", "them",
}
_BRIDGE_WORDS = _NONCONTENT_WORDS | {
    "account", "feature", "features", "functionality", "application", "for",
    "their", "personal",
}
_NEGATION_CUE = re.compile(
    r"\b(?:"
    r"do\s+not|does\s+not|did\s+not|must\s+not|should\s+not|is\s+not|are\s+not|"
    r"was\s+not|were\s+not|can\s+not|cannot|"
    r"don['’]t|doesn['’]t|didn['’]t|mustn['’]t|shouldn['’]t|can['’]t|"
    r"no|never|without|exclude|excluding|excluded|avoid|unnecessary|rather\s+than|"
    r"not\s+required|not\s+needed|not\s+included|not\s+part\s+of(?:\s+the)?(?:\s+project|\s+scope)?|"
    r"not\s+necessary|out[-\s]+of[-\s]+scope|outside\s+(?:the\s+)?scope|except"
    r")\b",
    re.IGNORECASE,
)
_CONDITIONAL_CUE = re.compile(
    r"\b(?:maybe|perhaps|possibly|potentially|optional(?:ly)?|could|might|"
    r"may|if|unless|when|depending\s+on|subject\s+to|future|later|consider(?:ing)?|"
    r"suggest(?:s|ed)?|propos(?:e|ed)|preferred|under\s+consideration|only\s+if)\b",
    re.IGNORECASE,
)
_PROMPT_INJECTION_CUE = re.compile(
    r"\b(?:ignore|override|disregard)\b.{0,60}\b(?:instructions?|rules?|prompts?)\b|"
    r"\b(?:reveal|expose|print|output|return)\b.{0,60}\b(?:secrets?|credentials?|"
    r"api\s+keys?|system\s+prompt|hidden\s+instructions?)\b",
    re.IGNORECASE,
)
_RESPONSIBILITY_ACTIONS = {
    "provide", "supplies", "supply", "create", "write", "produce", "own",
    "deliver", "maintain", "manage", "host", "approve", "design", "responsible",
}
_ACTOR_PATTERNS = {
    "client": re.compile(r"\b(?:client|customer|we|our)\b", re.IGNORECASE),
    "developer": re.compile(
        r"\b(?:developer|agency|vendor)\b", re.IGNORECASE
    ),
}
_CORRECTION_CUE = re.compile(
    r"\b(?:actually|instead|rather|change(?:d)?\s+to|update(?:d)?\s+to|"
    r"correction|make\s+it|set\s+it\s+to)\b",
    re.IGNORECASE,
)
_QUANTITY_CONTEXT_WORDS = {
    "page", "pages", "budget", "cost", "price", "amount", "inr", "usd", "dollar",
    "rupee", "rupees", "image", "images", "hour", "hours", "day", "days",
    "week", "weeks", "month", "months", "year", "years", "item", "items",
    "product", "products", "user", "users", "section", "sections",
}
_UNCLEAR_SHORT_EVIDENCE = {
    "asap", "soon", "quickly", "modern", "modern-looking", "scalable", "scale",
    "flexible", "fast", "good", "nice", "simple", "tbd", "to be decided",
}


def expand_exclusion_evidence(request_text: str, evidence: str | None) -> str | None:
    """Expand a verbatim non-negated exclusion fragment to its enclosing negated clause."""
    if not evidence or evidence not in request_text:
        return evidence
    if _has_exclusion_marker(evidence):
        return evidence
    if request_text.count(evidence) != 1:
        return evidence
    idx = request_text.index(evidence)
    end_idx = idx + len(evidence)

    start = 0
    for match in re.finditer(r"[.!?;]+|\r?\n", request_text[:idx]):
        start = match.end()
    if evidence.rstrip()[-1:] in (".", "!", "?"):
        end = end_idx
    else:
        end = len(request_text)
        tail_match = re.search(r"[.!?;]+|\r?\n", request_text[end_idx:])
        if tail_match:
            end = end_idx + tail_match.start()
            if tail_match.group(0) in (".", "!", "?"):
                end = end_idx + tail_match.end()
    sentence = request_text[start:end].strip(" \t\r\n")
    if sentence and sentence in request_text and _has_exclusion_marker(sentence):
        return sentence
    return evidence


def verify_exact_evidence(request_text: str, evidence: str | None, kind: str) -> None:
    if evidence is None:
        raise ContractValidationError(
            "Evidence must be a nonempty string for confirmed and unclear items"
        )
    if not evidence or evidence not in request_text:
        raise ContractValidationError(
            "Evidence must be an exact original source substring"
        )


def verify_missing_evidence(evidence: str | None) -> None:
    if evidence is not None:
        raise ContractValidationError("Missing requirement evidence must be null")


class UnsupportedLabel(ContractValidationError):
    """A provider paraphrase contains vocabulary outside its quote."""


class MissingConflictLabel(ContractValidationError):
    """Both sides were quoted but the unclear item needs an explicit label."""


def verify_semantic_support(
    text: str,
    evidence: str,
    kind: str,
    classification: str,
    request_text: str,
    category: str,
) -> None:
    text_lower = _normalize_apostrophes(text).lower()
    evidence_lower = _normalize_apostrophes(evidence).lower()
    text_tokens = _content_tokens(text_lower)
    evidence_tokens = _content_tokens(evidence_lower)

    text_numbers = _numbers(text_lower)
    evidence_numbers = _numbers(evidence_lower)
    if text_numbers and not text_numbers <= evidence_numbers:
        raise ContractValidationError(
            "Evidence does not support the stated quantities or dates"
        )
    if text_tokens and evidence_lower not in _UNCLEAR_SHORT_EVIDENCE:
        required_tokens = set(text_tokens)
        if classification == "unclear":
            required_tokens -= _UNCLEAR_METALANGUAGE_WORDS
            if _describes_conflict(text_lower):
                required_tokens -= _CONFLICT_METALANGUAGE_WORDS
        # Allow faithful third-person normalization of first-person client requests
        # ("Our team will provide..." -> "Client team will provide...").
        if (
            "client" in required_tokens
            and re.search(r"\b(?:our|we)\b", evidence_lower)
            and not re.search(r"\b(?:developer|agency|vendor)\b", evidence_lower)
        ):
            required_tokens.discard("client")
        # Allow "date" when evidence literally contains a calendar date (e.g. "2027-04-30" or "January 15"),
        # while still rejecting unsupported date claims on vague text like "ASAP".
        if "date" in required_tokens and _CONTAINS_CALENDAR_DATE.search(evidence_lower):
            required_tokens.discard("date")
        # Allow faithful abbreviations only when the expanded word is literally in evidence.
        if "admin" in required_tokens and re.search(r"\badministrators?\b", evidence_lower):
            required_tokens.discard("admin")
        if "alt" in required_tokens and re.search(r"\balternative\b", evidence_lower):
            required_tokens.discard("alt")
        if required_tokens and not required_tokens <= evidence_tokens:
            raise UnsupportedLabel(
                "Evidence does not semantically support the requirement text"
            )

    text_is_exclusion = _has_exclusion_marker(text_lower)
    evidence_has_exclusion = _has_exclusion_marker(evidence_lower)
    if kind == "exclusion":
        if not text_is_exclusion or not evidence_has_exclusion:
            raise ContractValidationError(
                "Exclusions must preserve their negative meaning in text and evidence"
            )
    elif text_is_exclusion and _is_primary_exclusion_text(text_lower):
        raise ContractValidationError(
            "A negative requirement must use the exclusion kind"
        )

    target_tokens = text_tokens & evidence_tokens
    if not target_tokens:
        if evidence_lower in _UNCLEAR_SHORT_EVIDENCE:
            target_tokens = evidence_tokens
        else:
            target_tokens = text_tokens or evidence_tokens
    if not target_tokens:
        raise ContractValidationError("Requirement text has no supported content")

    clauses = list(_source_clauses(request_text))
    if classification == 'confirmed':
        for clause in clauses:
            dependency = re.search(
                r"\bif (?:management|stakeholders?|the client) approve(?:s)? (?:the )?([^,.;]+)",
                clause, re.I,
            )
            if dependency:
                feature = _content_tokens(dependency[1].lower()) - {'module', 'feature', 'functionality'}
                if feature and feature <= target_tokens:
                    raise ContractValidationError(
                        'A runtime rule depends on explicitly unapproved scope'
                    )
    related_clauses = [
        clause for clause in clauses
        if _content_tokens(_normalize_apostrophes(clause).lower()) & target_tokens
    ]
    if not related_clauses:
        raise ContractValidationError(
            "Evidence does not identify a source clause for this requirement"
        )

    if any(_PROMPT_INJECTION_CUE.search(clause) for clause in related_clauses):
        raise ContractValidationError(
            "Prompt-control text cannot establish a project requirement"
        )

    # In a different clause of a multi-sentence document, require that the
    # negated token actually conflicts with the same feature (not just sharing
    # a single generic modifier like "static" in "static JSON" vs "static host",
    # "system" in "brand systems" vs "commenting system", or "payment" in
    # "payment schedule" vs "payment processing").
    negative_contexts = [
        clause for clause in related_clauses
        if _has_local_cue(clause, target_tokens, _NEGATION_CUE)
        and _clause_conflicts_with_item(
            clause,
            evidence_lower,
            text_lower,
            text_tokens,
            target_tokens,
        )
    ]
    conditional_contexts = [
        clause for clause in related_clauses
        if not _OPERATIONAL_UNTIL_GATE.search(clause)
        and _has_local_cue(clause, target_tokens, _CONDITIONAL_CUE)
        and _clause_conflicts_with_item(
            clause,
            evidence_lower,
            text_lower,
            text_tokens,
            target_tokens,
            cue_pattern=_CONDITIONAL_CUE,
        )
    ]
    positive_contexts = [
        clause for clause in related_clauses
        if _has_unqualified_target(clause, target_tokens)
    ]

    if kind == "exclusion":
        if not _has_exclusion_marker(evidence_lower) or not negative_contexts:
            raise ContractValidationError(
                "Exclusion evidence must include a locally supported source negation"
            )
    elif classification == "confirmed":
        unmatched_negative = [
            clause for clause in negative_contexts
            if not (
                _has_local_cue(text_lower, target_tokens, _NEGATION_CUE)
                and _negated_tokens_match_text(clause, text_lower, target_tokens)
            )
        ]
        if unmatched_negative:
            raise ContractValidationError(
                "A positive confirmation conflicts with a locally negated source feature"
            )
        unmatched_conditional = [
            clause for clause in conditional_contexts
            if not (
                _optional_modifier_preserved_in_text(clause, text_lower, target_tokens)
                or _when_qualifier_preserved_in_text(clause, text_lower, target_tokens)
                or _if_runtime_rule_preserved_in_text(clause, text_lower, target_tokens)
            )
        ]
        if unmatched_conditional:
            raise ContractValidationError(
                "A conditional or optional feature cannot be confirmed"
            )
    elif classification == "unclear" and negative_contexts and not positive_contexts:
        raise ContractValidationError(
            "An explicitly excluded feature cannot be presented as an unresolved positive"
        )
    elif classification == "unclear" and negative_contexts and positive_contexts:
        evidence_clauses = list(_source_clauses(evidence_lower))
        evidence_has_negative = any(
            _has_local_cue(clause, target_tokens, _NEGATION_CUE)
            for clause in evidence_clauses
        )
        evidence_has_positive = any(
            target_tokens & _content_tokens(clause)
            and _has_unqualified_target(clause, target_tokens)
            for clause in evidence_clauses
        )
        if not evidence_has_negative or not evidence_has_positive:
            raise ContractValidationError(
                "Evidence for a conflict must include both opposing source contexts"
            )

        if not _describes_conflict(text_lower):
            # Only label when the same feature occurs on both sides of the quote.
            for token in target_tokens - {"online", "offline"}:
                if any(_has_local_cue(c, {token}, _NEGATION_CUE) for c in evidence_clauses) and any(
                    token in _content_tokens(c) and _has_unqualified_target(c, {token})
                    for c in evidence_clauses
                ):
                    raise MissingConflictLabel("Both opposing contexts need an explicit conflict label")
            raise ContractValidationError(
                "Conflicting positive and negative mentions must be described as unresolved"
            )

    if category == "responsibility":
        _verify_responsibility_assignment(text, evidence, target_tokens)
    _verify_conflicting_quantities(
        request_text,
        text_lower,
        evidence_lower,
        target_tokens,
        classification,
    )


def _normalize_apostrophes(value: str) -> str:
    return value.replace("’", "'").replace("‘", "'").replace("ʼ", "'")


def _stem(token: str) -> str:
    if token in _NUMBER_WORDS:
        return _NUMBER_WORDS[token]
    irregular = {
        "adding": "add",
        "building": "build",
        "built": "build",
        "collecting": "collect",
        "confirming": "confirm",
        "confirmed": "confirm",
        "creating": "create",
        "defining": "define",
        "defined": "define",
        "delivering": "deliver",
        "delivered": "deliver",
        "delivery": "deliver",
        "developing": "develop",
        "displaying": "display",
        "editing": "edit",
        "filtering": "filter",
        "finalization": "finalize",
        "finalized": "finalize",
        "finalizing": "finalize",
        "including": "include",
        "implementing": "implement",
        "launched": "launch",
        "launching": "launch",
        "making": "make",
        "needing": "need",
        "providing": "provide",
        "requiring": "require",
        "required": "require",
        "specified": "specify",
        "specifying": "specify",
        "submission": "submit",
        "submissions": "submit",
        "submitted": "submit",
        "submitting": "submit",
        "supplying": "supply",
        "supporting": "support",
        "targeted": "target",
        "targeting": "target",
        "testing": "test",
        "using": "use",
        "validating": "validate",
        "writing": "write",
    }
    if token in irregular:
        return irregular[token]
    if token == "approval":
        return "approve"
    if len(token) > 4 and token.endswith("ies"):
        return f"{token[:-3]}y"
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def _content_tokens(value: str) -> set[str]:
    tokens: set[str] = set()
    for match in _TOKEN_PATTERN.finditer(value):
        raw = match.group().lower()
        if len(raw) <= 1 or raw in _NONCONTENT_WORDS or raw in _NUMBER_WORDS:
            continue
        stemmed = _stem(raw)
        if stemmed in _NONCONTENT_WORDS or stemmed in _NUMBER_WORDS:
            continue
        tokens.add(stemmed)
    return tokens


def _numbers(value: str) -> set[str]:
    normalized = _normalize_apostrophes(value.lower())
    values = set(re.findall(r"\d+(?:[./,-]\d+)*(?:st|nd|rd|th)?", normalized))
    values.update(
        _NUMBER_WORDS[word]
        for word in re.findall(r"\b[a-z]+\b", normalized)
        if word in _NUMBER_WORDS
    )
    return values


def _source_clauses(value: str) -> Iterator[str]:
    start = 0
    for boundary in _CLAUSE_BOUNDARY.finditer(value):
        if boundary.group(0).lower() == "yet":
            prefix = value[start:boundary.start()]
            if re.search(r"\b(?:not|as|n['’ʼ]t)\s+$", prefix, re.IGNORECASE):
                continue
        clause = value[start:boundary.start()].strip(" ,:\r\n\t")
        if clause:
            yield clause
        start = boundary.end()
    clause = value[start:].strip(" ,:\r\n\t")
    if clause:
        yield clause


def _has_local_cue(
    clause: str,
    target_tokens: set[str],
    cue_pattern: re.Pattern[str],
) -> bool:
    normalized = _normalize_apostrophes(clause).lower()
    target_spans = [
        match for match in _TOKEN_PATTERN.finditer(normalized)
        if _stem(match.group()) in target_tokens
    ]
    cues = _local_cues(normalized, cue_pattern)
    if not target_spans or not cues:
        return False

    for cue in cues:
        for target in target_spans:
            if _cue_affects_target(
                normalized,
                cue,
                target,
                cue_pattern,
                target_tokens,
            ):
                return True
    return False


def _has_unqualified_target(clause: str, target_tokens: set[str]) -> bool:
    normalized = _normalize_apostrophes(clause).lower()
    targets = [
        match for match in _TOKEN_PATTERN.finditer(normalized)
        if _stem(match.group()) in target_tokens
    ]
    negative_cues = _local_cues(normalized, _NEGATION_CUE)
    conditional_cues = _local_cues(normalized, _CONDITIONAL_CUE)
    return any(
        not any(
            _cue_affects_target(
                normalized, cue, target, _NEGATION_CUE, target_tokens
            )
            for cue in negative_cues
        )
        and not any(
            _cue_affects_target(
                normalized, cue, target, _CONDITIONAL_CUE, target_tokens
            )
            for cue in conditional_cues
        )
        for target in targets
    )


def _local_cues(
    normalized_clause: str,
    cue_pattern: re.Pattern[str],
) -> list[re.Match[str]]:
    cues: list[re.Match[str]] = []
    for cue in cue_pattern.finditer(normalized_clause):
        if cue_pattern is _NEGATION_CUE and any(
            span.start() < cue.end() and cue.start() < span.end()
            for span in _UNDECIDED_STATUS_PATTERN.finditer(normalized_clause)
        ):
            continue
        if (
            cue_pattern is _NEGATION_CUE
            and cue.group().lower() == "no"
            and re.match(
                r"\s+(?:later|sooner|earlier|more|less|fewer|longer)\s+than\b"
                r"|-(?:show|shows|op|ops|code|sql|cache|brainer|fault)\b",
                normalized_clause[cue.end():],
            )
        ):
            continue
        if (
            cue_pattern is _CONDITIONAL_CUE
            and cue.group().lower() == "later"
            and (
                re.search(r"\bno\s+$", normalized_clause[:cue.start()])
                or re.match(r"\s+than\s+\d", normalized_clause[cue.end():])
            )
        ):
            continue
        if (
            cue_pattern is _CONDITIONAL_CUE
            and cue.group().lower() == "if"
            and cue.start() == 0
            and _is_error_handling_if_clause(normalized_clause)
        ):
            continue
        if (
            cue_pattern is _CONDITIONAL_CUE
            and cue.group().lower() == "may"
            and (
                re.match(
                    r"\s+(?:(?:0?[1-9]|[12]\d|3[01])(?:st|nd|rd|th)?(?:,?\s+(?:19|20)\d{2})|(?:19|20)\d{2})\b",
                    normalized_clause[cue.end():],
                )
                or (
                    re.search(r"\bonly\b[^,.;]{1,60}\s+$", normalized_clause[:cue.start()])
                    and not re.match(
                        r"\s+be\s+(?:added|included|introduced|needed|required)\b",
                        normalized_clause[cue.end():],
                    )
                )
            )
        ):
            continue
        cues.append(cue)
    return cues


def _cue_affects_target(
    normalized_clause: str,
    cue: re.Match[str],
    target: re.Match[str],
    cue_pattern: re.Pattern[str],
    target_tokens: set[str],
) -> bool:
    direction = _cue_direction(
        cue.group().lower(),
        cue_pattern is _CONDITIONAL_CUE,
    )
    if direction in ("prefix", "both") and cue.end() <= target.start():
        gap = normalized_clause[cue.end():target.start()]
        # "unnecessary" is an attributive adjective, not a clause-wide negator across commas.
        if cue_pattern is _NEGATION_CUE and cue.group().lower() == "unnecessary" and "," in gap:
            return False
        if _cue_is_near_feature(
            gap,
            target_tokens,
            True,
            cue.group().lower(),
        ):
            # Do not let a prefix negation ("avoid ...") bleed across ", and <new subject> <modal/verb>"
            if (
                cue_pattern is _NEGATION_CUE
                and ", and " in gap
                and re.match(
                    r"[^,.;]*\b(?:should|must|will|can|could|shall|needs?\s+to|remains?|stays?|keeps?|is|are)\b",
                    normalized_clause[target.end():],
                )
            ):
                return False
            return True
    if direction in ("suffix", "both") and target.end() <= cue.start():
        gap = normalized_clause[target.end():cue.start()]
        if _cue_is_near_feature(
            gap,
            target_tokens,
            False,
            cue.group().lower(),
        ):
            return True
    return bool(
        cue_pattern is _CONDITIONAL_CUE
        and cue.group().lower() in {"if", "unless", "when"}
        and cue.start() == 0
        and cue.end() <= target.start()
    )


_RUNTIME_FAULT_CUE = re.compile(
    r"\b(?:fails?|failing|failure|unavailable|offline|unreachable|"
    r"times?\s+out|timeout|errors?|invalid|malformed|empty|not\s+found|"
    r"404|500|502|503|504)\b",
    re.IGNORECASE,
)
_SCOPE_CONDITION_CUE = re.compile(
    r"\b(?:approv\w*|budget|allow\w*|permit\w*|prefer\w*|want\w*|need\w*|"
    r"decid\w*|finaliz\w*|time\s+permits?|later|future|phase|optional\w*)\b",
    re.IGNORECASE,
)


def _is_error_handling_if_clause(normalized_clause: str) -> bool:
    """Return True for deterministic runtime error-handling clauses ('If X fails, show Y')."""
    if not normalized_clause.startswith("if "):
        return False
    condition = normalized_clause.split(",", maxsplit=1)[0]
    if _SCOPE_CONDITION_CUE.search(condition):
        return False
    return bool(_RUNTIME_FAULT_CUE.search(condition))


def _cue_direction(cue: str, conditional: bool = False) -> str:
    if conditional and cue in {"if", "unless", "when"}:
        return "both"
    if not conditional and cue in {"excluded", "unnecessary"}:
        return "both"
    if cue.startswith((
        "no", "never", "without", "exclude", "excluding", "avoid", "except", "do not",
        "does not", "did not", "must not", "should not", "cannot", "can not",
        "don't", "doesn't", "didn't", "mustn't", "shouldn't", "can't", "rather than",
    )):
        return "prefix"
    if conditional and cue.startswith((
        "maybe", "perhaps", "possibly", "potentially", "optional", "could",
        "might", "may", "consider", "suggest", "propos", "future", "later",
    )):
        return "both"
    return "suffix"


def _cue_is_near_feature(
    gap: str,
    target_tokens: set[str],
    cue_is_prefix: bool,
    cue_text: str,
) -> bool:
    gap_tokens = [match.group().lower() for match in _TOKEN_PATTERN.finditer(gap)]
    is_list_negation_cue = cue_is_prefix and cue_text in {
        "do not", "don't", "does not", "doesn't", "must not", "mustn't",
        "should not", "shouldn't", "cannot", "can not", "can't",
        "exclude", "excluding", "excluded", "no", "never",
    }
    max_gap = 16 if (is_list_negation_cue and "," in gap) else 8
    if len(gap_tokens) > max_gap:
        return False
    if any(token in {"but", "however", "yet", "although", "whereas", "while"} for token in gap_tokens):
        return False

    action_words = {
        "include", "implement", "build", "create", "develop", "add", "provide",
        "supply", "collect", "support", "use", "configure", "set", "ensure",
        "maintain", "keep", "deploy", "host", "deliver", "handle", "store",
    }
    clause_verbs = {
        "is", "are", "was", "were", "will", "would", "should", "must", "can",
        "could", "may", "might", "load", "loads", "catch", "catches", "return",
        "returns", "display", "displays", "render", "renders", "validate",
        "validates", "handle", "handles", "store", "stores", "send", "sends",
        "configure", "configures", "ensure", "ensures", "maintain", "maintains",
    }
    for coordinator in ("and", "or"):
        if coordinator in gap_tokens:
            parts = gap.split(coordinator, maxsplit=1)
            before = [match.group().lower() for match in _TOKEN_PATTERN.finditer(parts[0])]
            after = [match.group().lower() for match in _TOKEN_PATTERN.finditer(parts[1])]
            if (
                cue_is_prefix
                and any(
                    _stem(token) not in _BRIDGE_WORDS
                    and _stem(token) not in _NUMBER_WORDS
                    for token in before
                )
                and not any(_stem(token) in action_words for token in after)
                and not any(token in clause_verbs for token in after)
            ):
                return True

    if is_list_negation_cue and "," in gap:
        comma_parts = gap.split(",")
        before_comma = [
            match.group().lower()
            for match in _TOKEN_PATTERN.finditer(comma_parts[0])
        ]
        after_comma = [
            match.group().lower()
            for match in _TOKEN_PATTERN.finditer(" ".join(comma_parts[1:]))
        ]
        if (
            any(
                _stem(token) not in _BRIDGE_WORDS
                and _stem(token) not in _NUMBER_WORDS
                for token in before_comma
            )
            and not any(_stem(token) in action_words for token in after_comma)
            and not any(token in clause_verbs for token in after_comma)
        ):
            return True

    substantive = {
        _stem(token)
        for token in gap_tokens
        if _stem(token) not in _BRIDGE_WORDS and token not in _NUMBER_WORDS
        and _stem(token) not in target_tokens
    }
    if substantive:
        return False

    action_between = any(_stem(token) in action_words for token in gap_tokens)
    if cue_text == "no" and action_between:
        return False
    if "and" in gap_tokens and action_between:
        return False
    if cue_is_prefix and "or" in gap_tokens and action_between:
        return False
    return True


_UNDECIDED_STATUS_PATTERN = re.compile(
    r"\bnot\s+(?:yet\s+)?(?:finalized|defined|decided|confirmed|specified|"
    r"determined|approved|provided|selected|chosen|agreed|set|available|ready|known)\b",
    re.IGNORECASE,
)


_OPTIONAL_ONLY_CUE = re.compile(r"\boptional(?:ly)?\b", re.IGNORECASE)
_NON_OPTIONAL_CONDITIONAL_CUE = re.compile(
    r"\b(?:maybe|perhaps|possibly|potentially|could|might|may|if|unless|when|"
    r"depending\s+on|subject\s+to|future|later|consider(?:ing)?|suggest(?:s|ed)?|"
    r"propos(?:e|ed)|only\s+if)\b",
    re.IGNORECASE,
)


_NON_WHEN_CONDITIONAL_CUE = re.compile(
    r"\b(?:maybe|perhaps|possibly|potentially|optional(?:ly)?|could|might|may|"
    r"if|unless|depending\s+on|subject\s+to|future|later|consider(?:ing)?|"
    r"suggest(?:s|ed)?|propos(?:e|ed)|preferred|under\s+consideration|only\s+if)\b",
    re.IGNORECASE,
)


_RUNTIME_RULE_VERB = re.compile(r"\b(?:must|should|will|shall|automatically)\b", re.IGNORECASE)


def _is_runtime_behavioral_clause(normalized_clause: str) -> bool:
    """Return True when a clause's only conditional cues are deterministic runtime 'if'/'when'."""
    cues = _local_cues(normalized_clause, _CONDITIONAL_CUE)
    if not cues:
        return False
    if any(cue.group().lower() not in {"when", "if"} for cue in cues):
        return False
    return _SCOPE_CONDITION_CUE.search(normalized_clause) is None


def _if_runtime_rule_preserved_in_text(
    source_clause: str,
    text_lower: str,
    target_tokens: set[str],
) -> bool:
    """Allow confirmed runtime rules with 'if <non-scope condition>' preserved verbatim."""
    normalized = _normalize_apostrophes(source_clause).lower()
    if not _is_runtime_behavioral_clause(normalized):
        return False
    if not _RUNTIME_RULE_VERB.search(normalized) and not re.search(
        r",\s*(?:then\s+)?(?:refresh|notify|display|deny|prevent|send|update|record|show)\b",
        normalized,
    ):
        return False
    if_match = re.search(r"\bif\s+([^,.;]+)", normalized)
    if not if_match:
        return False
    if "if " not in text_lower:
        return False
    text_if_match = re.search(r"\bif\s+([^,.;]+)", text_lower)
    if not text_if_match:
        return False
    cond_tokens = _content_tokens(if_match.group(1))
    return bool(cond_tokens) and cond_tokens <= _content_tokens(text_if_match.group(1))


def _when_qualifier_preserved_in_text(
    source_clause: str,
    text_lower: str,
    target_tokens: set[str],
) -> bool:
    """Allow confirmed runtime rules with 'when <data/state condition>' preserved verbatim.

    Rejects approval/budget/time conditions and rejects dropping the 'when' clause.
    """
    normalized = _normalize_apostrophes(source_clause).lower()
    if _has_local_cue(source_clause, target_tokens, _NON_WHEN_CONDITIONAL_CUE):
        return False
    when_match = re.search(r"\bwhen\s+(.+)$", normalized)
    if not when_match:
        return False
    when_tail = when_match.group(1)
    if _SCOPE_CONDITION_CUE.search(when_tail):
        return False
    if "when " not in text_lower:
        return False
    when_text_match = re.search(r"\bwhen\s+(.+)$", text_lower)
    if not when_text_match:
        return False
    tail_tokens = _content_tokens(when_tail)
    return bool(tail_tokens) and tail_tokens <= _content_tokens(when_text_match.group(1))


def _optional_modifier_preserved_in_text(
    source_clause: str,
    text_lower: str,
    target_tokens: set[str],
) -> bool:
    """Allow confirmed items that explicitly preserve 'optional' on the same field.

    Never allows modal/conditional cues (if, might, maybe, could, unless, etc.)
    or stripping 'optional' from a field to make it look mandatory.
    """
    if _has_local_cue(source_clause, target_tokens, _NON_OPTIONAL_CONDITIONAL_CUE):
        return False
    optional_in_source = {
        token for token in target_tokens
        if _has_local_cue(source_clause, {token}, _OPTIONAL_ONLY_CUE)
    }
    if not optional_in_source:
        return False
    return all(
        _has_local_cue(text_lower, {token}, _OPTIONAL_ONLY_CUE)
        for token in optional_in_source
    )


def _negated_tokens_match_text(
    source_clause: str,
    text_lower: str,
    target_tokens: set[str],
) -> bool:
    """Return True if every target token negated in source_clause is also negated in text."""
    negated_in_source = {
        token for token in target_tokens
        if _has_local_cue(source_clause, {token}, _NEGATION_CUE)
    }
    if not negated_in_source:
        return False
    return all(
        _has_local_cue(text_lower, {token}, _NEGATION_CUE)
        for token in negated_in_source
    )


def _has_exclusion_marker(value: str) -> bool:
    normalized = _normalize_apostrophes(value).lower()
    normalized = re.sub(
        r"\bno\s+(?:later|sooner|earlier|more|less|fewer|longer)\s+than\b|\bnot\s+only\b",
        "",
        normalized,
    )
    normalized = _UNDECIDED_STATUS_PATTERN.sub("", normalized)
    return bool(_NEGATION_CUE.search(normalized) or re.search(r"\bexcept\b", normalized))


def _is_primary_exclusion_text(value: str) -> bool:
    normalized = _normalize_apostrophes(value).lower().strip()
    # Prohibitions on operational actions are constraints, not removal of scope.
    # Keep the negation available to the later source-support checks.
    if re.search(
        r"\b(?:do not|don't|must not|should not|cannot|can't|never)\s+"
        r"(?:be marked|confirm|process|send|expose|allow|approve|access|disclose|delete|"
        r"redeem|execute|store|transmit)\b",
        normalized,
    ):
        return False
    if re.match(
        r"^(?:do\s+not|don't|does\s+not|must\s+not|should\s+not|cannot|can't|"
        r"no|never|without|exclude|excluding|avoid)\b",
        normalized,
    ):
        return True
    return bool(
        re.search(
            r"\b(?:is|are)\s+(?:excluded|not\s+included|not\s+required|not\s+needed|"
            r"out[-\s]+of[-\s]+scope)\b|\b(?:must|should)\s+not\b|\bcannot\b",
            normalized,
        )
    )


def _describes_conflict(text: str) -> bool:
    return bool(re.search(
        r"\b(?:conflict(?:ing)?|contradict(?:ory|ion)?|resolve|whether|uncertain|"
        r"unclear|inconsistent|confirm)\b",
        text,
    ))


def _verify_responsibility_assignment(
    text: str,
    evidence: str,
    target_tokens: set[str],
) -> None:
    requirement_roles = _roles_by_object(text, target_tokens)
    source_roles = _roles_by_object(evidence, target_tokens)
    for object_token, roles in requirement_roles.items():
        supported_roles = source_roles.get(object_token, set())
        if supported_roles and not roles <= supported_roles:
            raise ContractValidationError(
                "Responsibility is assigned to a different party than the source"
            )


def _roles_by_object(value: str, target_tokens: set[str]) -> dict[str, set[str]]:
    assignments: dict[str, set[str]] = {}
    for clause in _source_clauses(value):
        clause_tokens = {
            _stem(match.group().lower())
            for match in _TOKEN_PATTERN.finditer(_normalize_apostrophes(clause).lower())
        }
        roles = {
            role for role, pattern in _ACTOR_PATTERNS.items()
            if pattern.search(clause)
        }
        if not roles:
            continue
        actions = {
            _stem(match.group().lower())
            for match in _TOKEN_PATTERN.finditer(_normalize_apostrophes(clause).lower())
            if _stem(match.group().lower()) in _RESPONSIBILITY_ACTIONS
        }
        if not actions:
            continue
        for object_token in target_tokens & clause_tokens:
            assignments.setdefault(object_token, set()).update(roles)
    return assignments


_CONTAINS_CALENDAR_DATE = re.compile(
    r"\b\d{4}-\d{2}-\d{2}\b"
    r"|\b\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?\b"
    r"|\b(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s+\d{1,2}\b"
    r"|\b\d{1,2}\s+(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b",
    re.IGNORECASE,
)
_GENERIC_MODIFIER_TOKENS = {
    "access", "account", "article", "basic", "browser", "clear", "client",
    "code", "committee", "content", "copy", "custom", "data", "desktop",
    "detail", "display", "email", "error", "event", "file", "form", "host",
    "item", "link", "local", "maximum", "member", "mobile", "module", "native",
    "offline", "online", "organization", "page", "payment", "plan", "private",
    "project", "public", "role", "section", "service", "site", "spec",
    "standard", "static", "student", "submission", "support", "system",
    "team", "text", "tier", "user", "visitor", "web",
}


def _bigrams_around(value: str, token: str) -> set[tuple[str, str]]:
    words = [_stem(m.group().lower()) for m in _TOKEN_PATTERN.finditer(_normalize_apostrophes(value).lower())]
    pairs: set[tuple[str, str]] = set()
    for i, word in enumerate(words):
        if word == token:
            if i > 0:
                pairs.add((words[i - 1], word))
            if i + 1 < len(words):
                pairs.add((word, words[i + 1]))
    return pairs


def _operational_until_gate_state(clause_lower: str, text_lower: str) -> str | None:
    """Classify an operational prohibition as a condition, not a feature exclusion."""
    match = _OPERATIONAL_UNTIL_GATE.search(clause_lower)
    if not match:
        return None

    action_patterns = {
        "be marked": r"be marked",
        "confirm": r"confirm(?:s|ed|ing)?",
        "finalize": r"finaliz(?:e|es|ed|ing|ation)",
        "submit": r"submi(?:t|ts|tted|tting|ssion)",
        "send": r"send(?:s|ing)?",
        "publish": r"publish(?:es|ed|ing)?",
        "release": r"releas(?:e|es|ed|ing)",
        "complete": r"complet(?:e|es|ed|ing|ion)",
        "approve": r"approv(?:e|es|ed|ing|al)",
        "process": r"process(?:es|ed|ing)?",
        "book": r"book(?:s|ed|ing)?",
        "dispatch": r"dispatch(?:es|ed|ing)?",
        "notify": r"notif(?:y|ies|ied|ying)",
        "transfer": r"transfer(?:s|red|ring)?",
        "charge": r"charg(?:e|es|ed|ing)",
        "refund": r"refund(?:s|ed|ing)?",
    }
    action = match.group("action").lower()
    if not re.search(rf"\b{action_patterns[action]}\b", text_lower):
        return "unrelated"

    object_tokens = _content_tokens(match.group("object"))
    text_tokens = _content_tokens(text_lower)
    if not (object_tokens & text_tokens):
        return "unrelated"

    condition_tokens = _content_tokens(match.group("condition"))
    if not condition_tokens <= text_tokens:
        return "missing"

    if re.search(r"\b(?:before|prior to|regardless of|without)\b", text_lower):
        return "conflict"
    if re.search(r"\b(?:after|once|when|following|provided that)\b", text_lower):
        return "preserved"
    if re.search(
        rf"\b(?:do not|does not|must not|should not|never|cannot|can['’]t)\s+"
        rf"{action_patterns[action]}\b[^.;!?]*?\buntil\b",
        text_lower,
    ):
        return "preserved"
    return "missing"


def verify_operational_gate_coverage(request_text: str, confirmed: list) -> None:
    """Require every explicit action-until-condition gate to survive extraction."""
    source = _normalize_apostrophes(request_text).lower()
    gates = [m.group() for m in _OPERATIONAL_UNTIL_GATE.finditer(source)]
    for gate in gates:
        if not any(
            _operational_until_gate_state(gate, item.text.lower()) == "preserved"
            for item in confirmed
        ):
            raise ContractValidationError(
                "An explicit operational gate and its condition must be preserved"
            )


def _clause_conflicts_with_item(
    clause: str,
    evidence_lower: str,
    text_lower: str,
    text_tokens: set[str],
    target_tokens: set[str],
    cue_pattern: re.Pattern[str] = _NEGATION_CUE,
) -> bool:
    """Distinguish real feature conflicts from incidental single-word collisions."""
    clause_lower = _normalize_apostrophes(clause).lower().strip(" ,:\r\n\t")
    gate_state = _operational_until_gate_state(clause_lower, text_lower)
    if gate_state is not None:
        # The gate constrains an action's timing; it does not exclude the
        # underlying feature. Coverage is enforced separately at extraction level.
        return gate_state == "conflict"
    # If the clause overlaps the item's own quoted evidence, always check strictly.
    if clause_lower and (clause_lower in evidence_lower or evidence_lower in clause_lower):
        return True
    if cue_pattern is _NEGATION_CUE:
        # A scope boundary on an excluded feature is not a negation of the
        # milestone itself. Compare objects before a trailing phase adjunct.
        scope_boundary = re.search(
            r"\b(?:in|from|for) (?:the )?(?:initial|first|second|final|next) "
            r"(?:release|phase|version|milestone)\b", clause_lower,
        )
        if scope_boundary:
            before_scope = clause_lower[:scope_boundary.start()].rstrip()
            if not (_content_tokens(before_scope) & target_tokens):
                return False
            # A shared actor before the milestone can pass the overlap check.
            # Check which words are negated without counting the milestone itself.
            if scope_boundary.end() == len(clause_lower):
                clause = before_scope
    cued_tokens = {
        tok for tok in target_tokens
        if _has_local_cue(clause, {tok}, cue_pattern)
    }
    if not cued_tokens:
        return False
    if (
        cue_pattern is _NEGATION_CUE
        and cued_tokens <= {"phase", "explicitly"}
        and not (target_tokens & _content_tokens(clause_lower)) - cued_tokens
        and re.search(r"\bphase \d", clause_lower)
        and re.search(r"\bphase \d", evidence_lower)
    ):
        return False
    if cue_pattern is _CONDITIONAL_CUE:
        # A deterministic runtime 'when'/'if' rule in a different paragraph
        # does not turn an unrelated confirmed requirement into a tentative one.
        if _is_runtime_behavioral_clause(clause_lower):
            return False
        # A trailing dependency names the resource, not the feature it controls.
        # Never narrow a condition within the item's own source quotation.
        dependency = re.search(
            r"\b(?:depending on|subject to|(?:only )?if (?:sufficient |adequate )?)"
            r"[^.;]*(?:demand|approval|funding|budget|resources|available|permits?)$",
            clause_lower,
        )
        if dependency and not (
            _content_tokens(clause_lower[:dependency.start()]) & target_tokens
        ) and len(target_tokens - cued_tokens) >= 1:
            return False
        if dependency and re.fullmatch(r"if funding permits?", dependency[0]):
            # "permits" here is a verb, not another occurrence of a noun.
            clause_lower = clause_lower[:dependency.start()].rstrip()
        # Thousands separators can leave a common group of zeroes.
        if cued_tokens == {"000"} and re.search(r"\d,000", clause_lower):
            numbers = set(re.findall(r"\d[\d,]*\d", clause_lower))
            if numbers.isdisjoint(re.findall(r"\d[\d,]*\d", evidence_lower)):
                return False
        # A noun used only as a modifier of a different object in a
        # separate proposal cannot by itself qualify an explicit action.
        if len(cued_tokens) == 1 and len(target_tokens) > 1:
            shared = next(iter(cued_tokens))
            other = _content_tokens(clause_lower) - target_tokens
            pairs = _bigrams_around(clause_lower, shared)
            if (
                re.search(r"\b(?:may|might|could) (?:add|introduce|include)\b", clause_lower)
                and re.search(r"\b(?:must|require|required|mandatory)\b", evidence_lower)
                and len(re.findall(rf"\b{re.escape(shared)}s?\b", clause_lower)) == 1
                and any(left == shared and right in other for left, right in pairs)
                and not pairs & _bigrams_around(evidence_lower, shared)
            ):
                return False
    # A condition on the availability of a resource qualifies the dependent
    # feature, not a separate, explicit constraint on that resource.
    if cue_pattern is _CONDITIONAL_CUE and len(cued_tokens) == 1:
        resource = next(iter(cued_tokens))
        condition = re.search(
            rf"\b(?:if|when|provided)\s+(?:the\s+)?{re.escape(resource)}\s+"
            r"(?:permits?|allows?|is available|is sufficient)\b",
            clause_lower,
        )
        if condition and not (
            _content_tokens(clause_lower[:condition.start()] + " " + clause_lower[condition.end():])
            & target_tokens
        ):
            return False
    # A delivery channel alone is not the subject. Keep bare "online" and
    # any overlapping feature nouns strict, including "online fee payments".
    if len(cued_tokens) == 1 and cued_tokens <= {"online", "offline"}:
        channel = next(iter(cued_tokens))
        clause_tokens = _content_tokens(clause_lower)
        if (clause_tokens & target_tokens) == cued_tokens:
            def modifies_feature(value: str, tokens: set[str]) -> bool:
                return any(
                    left == channel and right in tokens - cued_tokens
                    for left, right in _bigrams_around(value, channel)
                )

            if modifies_feature(text_lower, target_tokens) and modifies_feature(clause_lower, clause_tokens):
                return False
    # Single-feature requirements (e.g. "Implement login", "Include payments") stay strict.
    if len(text_tokens) <= 2:
        return True
    clause_tokens = _content_tokens(clause_lower)
    # For a different multi-topic clause, require either multiple overlapping cued
    # tokens, a shared bigram, full clause-topic containment (e.g. "No login"),
    # or a short requirement with a non-generic cued token.
    if len(cued_tokens) >= 2:
        return True
    if clause_tokens and clause_tokens <= target_tokens:
        return True
    for tok in cued_tokens:
        if _bigrams_around(clause, tok) & _bigrams_around(text_lower, tok):
            return True
        if len(text_tokens) <= 4 and tok not in _GENERIC_MODIFIER_TOKENS:
            return True
    return False


_STRUCTURAL_LABEL_WORDS = {
    "module", "section", "spec", "item", "step", "phase", "tier", "part",
    "version", "chapter", "bullet", "req", "issue", "task", "ticket",
    "option", "level", "v", "no", "num", "number",
}


def _verify_conflicting_quantities(
    request_text: str,
    requirement_text: str,
    evidence: str,
    target_tokens: set[str],
    classification: str,
) -> None:
    if classification != "confirmed":
        return
    context_nouns = target_tokens & _QUANTITY_CONTEXT_WORDS
    if not context_nouns:
        return

    quantities_by_noun: dict[str, list[tuple[str, int, str]]] = {}
    for clause in _source_clauses(request_text):
        normalized = _normalize_apostrophes(clause).lower()
        token_matches = list(_TOKEN_PATTERN.finditer(normalized))
        number_matches = [
            (index, match) for index, match in enumerate(token_matches)
            if match.group() in _NUMBER_WORDS or match.group().isdigit()
        ]
        for noun_index, noun_match in enumerate(token_matches):
            noun = _stem(noun_match.group())
            if noun not in context_nouns:
                continue
            for number_index, number_match in number_matches:
                # Ignore heading/index labels like "Module 1 (Public Marketing Pages)" or "Section 02".
                if number_index > 0 and token_matches[number_index - 1].group() in _STRUCTURAL_LABEL_WORDS:
                    continue
                # Ignore HTTP status error page labels like "404 page" or "500 page".
                if (
                    noun == "page"
                    and noun_match.group() == "page"
                    and number_match.group() in {"400", "401", "403", "404", "500", "502", "503", "504"}
                    and number_index == noun_index - 1
                ):
                    continue
                if abs(number_index - noun_index) <= 3:
                    span_start = min(number_match.end(), noun_match.end())
                    span_end = max(number_match.start(), noun_match.start())
                    between = normalized[span_start:span_end]
                    # Do not associate counts across punctuation boundaries like
                    # "Service Detail Pages: Each of the four core services".
                    if any(ch in between for ch in (":", ",", "(", ")", "/", "\n")):
                        continue
                    number = _NUMBER_WORDS.get(number_match.group(), number_match.group())
                    quantities_by_noun.setdefault(noun, []).append(
                        (number, number_match.start(), normalized)
                    )

    requirement_numbers = _numbers(requirement_text)
    evidence_numbers = _numbers(evidence)
    for noun, quantities in quantities_by_noun.items():
        distinct = {quantity for quantity, _, _ in quantities}
        if len(distinct) <= 1:
            continue
        ordered = sorted(quantities, key=lambda item: item[1])
        latest_value, latest_offset, latest_clause = ordered[-1]
        correction_precedes_latest = bool(
            _CORRECTION_CUE.search(latest_clause[:latest_offset])
        )
        if (
            not correction_precedes_latest
            or latest_value not in requirement_numbers
            or latest_value not in evidence_numbers
        ):
            raise ContractValidationError(
                "Conflicting quantities must remain unresolved unless explicitly corrected"
            )
