"""Deterministic evidence integrity and conservative semantic checks."""

import re
from collections.abc import Iterator

from app.core.errors import ContractValidationError


_TOKEN_PATTERN = re.compile(r"[a-z0-9]+(?:'[a-z]+)?", re.IGNORECASE)
_CLAUSE_BOUNDARY = re.compile(
    r"[.!?;]+|\b(?:but|however|yet|although|whereas|while)\b",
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
    "would", "should", "could", "may", "might", "must", "can", "cannot",
    "do", "does", "did", "not", "no", "never", "without", "exclude", "excluding",
    "excluded", "avoid", "unnecessary", "include", "including", "implement",
    "build", "create", "develop", "add", "make", "use", "provide", "supplies",
    "supply", "deliver", "support", "collect", "require", "required", "needed",
    "need", "maybe", "perhaps", "possibly", "potentially", "optional",
    "optionally", "if", "unless", "when", "while", "depending", "subject",
    "later", "future", "consider", "suggest", "suggested", "proposed", "propose",
    "confirm", "define", "specify", "resolve", "conflicting", "conflict",
    "versus", "exact", "whether", "clarify", "decision", "decide", "count",
    "counts", "actually", "instead", "rather", "change", "changed", "update",
    "updated", "correction", "all", "any", "some", "other", "more", "less",
    "than", "up", "out", "outside", "scope", "part", "project", "only", "also",
    "then", "there", "here", "not", "after",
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
    r"no|never|without|exclude|excluding|excluded|avoid|unnecessary|"
    r"not\s+required|not\s+needed|not\s+included|not\s+part\s+of(?:\s+the)?(?:\s+project|\s+scope)?|"
    r"not\s+necessary|out[-\s]+of[-\s]+scope|outside\s+(?:the\s+)?scope|except"
    r")\b",
    re.IGNORECASE,
)
_CONDITIONAL_CUE = re.compile(
    r"\b(?:maybe|perhaps|possibly|potentially|optional(?:ly)?|could|might|"
    r"may|if|unless|when|depending\s+on|subject\s+to|future|later|consider|"
    r"suggest(?:s|ed)?|propos(?:e|ed)|only\s+if)\b",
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
    "client": re.compile(r"\b(?:client|customer)\b", re.IGNORECASE),
    "developer": re.compile(
        r"\b(?:developer|agency|vendor|team|we|our)\b", re.IGNORECASE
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
        if not text_tokens <= evidence_tokens:
            raise ContractValidationError(
                "Evidence does not semantically support the requirement text"
            )

    text_is_exclusion = _has_exclusion_marker(text_lower)
    evidence_has_exclusion = _has_exclusion_marker(evidence_lower)
    if kind == "exclusion":
        if not text_is_exclusion or not evidence_has_exclusion:
            raise ContractValidationError(
                "Exclusions must preserve their negative meaning in text and evidence"
            )
    elif text_is_exclusion:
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

    negative_contexts = [
        clause for clause in related_clauses
        if _has_local_cue(clause, target_tokens, _NEGATION_CUE)
    ]
    conditional_contexts = [
        clause for clause in related_clauses
        if _has_local_cue(clause, target_tokens, _CONDITIONAL_CUE)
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
        if negative_contexts:
            raise ContractValidationError(
                "A positive confirmation conflicts with a locally negated source feature"
            )
        if conditional_contexts:
            raise ContractValidationError(
                "A conditional or optional feature cannot be confirmed"
            )
    elif classification == "unclear" and negative_contexts and not positive_contexts:
        raise ContractValidationError(
            "An explicitly excluded feature cannot be presented as an unresolved positive"
        )
    elif classification == "unclear" and negative_contexts and positive_contexts:
        if not _describes_conflict(text_lower):
            raise ContractValidationError(
                "Conflicting positive and negative mentions must be described as unresolved"
            )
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
        "collecting": "collect",
        "creating": "create",
        "developing": "develop",
        "including": "include",
        "implementing": "implement",
        "making": "make",
        "providing": "provide",
        "supplying": "supply",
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
    return {
        _stem(match.group().lower())
        for match in _TOKEN_PATTERN.finditer(value)
        if match.group().lower() not in _NONCONTENT_WORDS
        and match.group().lower() not in _NUMBER_WORDS
        and len(match.group()) > 1
    }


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
        clause = value[start:boundary.start()].strip(" ,:")
        if clause:
            yield clause
        start = boundary.end()
    clause = value[start:].strip(" ,:")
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
        if (
            cue_pattern is _NEGATION_CUE
            and cue.group().lower() == "no"
            and re.match(
                r"\s+(?:later|sooner|earlier|more|less|fewer|longer)\s+than\b",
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
            and cue.group().lower() == "may"
            and re.match(
                r"\s+(?:\d{1,2}\s+)?(?:19|20)\d{2}\b",
                normalized_clause[cue.end():],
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
        if _cue_is_near_feature(
            gap,
            target_tokens,
            True,
            cue.group().lower(),
        ):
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


def _cue_direction(cue: str, conditional: bool = False) -> str:
    if conditional and cue in {"if", "unless", "when"}:
        return "both"
    if cue.startswith((
        "no", "never", "without", "exclude", "avoid", "except", "do not",
        "does not", "did not", "must not", "should not", "cannot", "can not",
        "don't", "doesn't", "didn't", "mustn't", "shouldn't", "can't",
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
    if len(gap_tokens) > 8:
        return False
    if any(token in {"but", "however", "yet", "although", "whereas", "while"} for token in gap_tokens):
        return False

    action_words = {
        "include", "implement", "build", "create", "develop", "add", "provide",
        "supply", "collect", "support", "use",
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


def _has_exclusion_marker(value: str) -> bool:
    normalized = _normalize_apostrophes(value).lower()
    if re.search(
        r"\bno\s+(?:later|sooner|earlier|more|less|fewer|longer)\s+than\b|\bnot\s+only\b",
        normalized,
    ):
        normalized = re.sub(
            r"\bno\s+(?:later|sooner|earlier|more|less|fewer|longer)\s+than\b|\bnot\s+only\b",
            "",
            normalized,
        )
    return bool(_NEGATION_CUE.search(normalized) or re.search(r"\bexcept\b", normalized))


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


def _verify_conflicting_quantities(
    request_text: str,
    requirement_text: str,
    evidence: str,
    target_tokens: set[str],
    classification: str,
) -> None:
    if classification != "confirmed":
        return
    if not target_tokens & _QUANTITY_CONTEXT_WORDS:
        return

    quantities: list[tuple[str, int, str]] = []
    for clause in _source_clauses(request_text):
        normalized = _normalize_apostrophes(clause).lower()
        token_matches = list(_TOKEN_PATTERN.finditer(normalized))
        number_matches = [
            match for match in token_matches
            if match.group() in _NUMBER_WORDS or match.group().isdigit()
        ]
        noun_positions = [
            index for index, match in enumerate(token_matches)
            if _stem(match.group()) in target_tokens & _QUANTITY_CONTEXT_WORDS
        ]
        for number_match in number_matches:
            number_index = next(
                index for index, item in enumerate(token_matches)
                if item.start() == number_match.start()
            )
            if any(abs(number_index - noun_index) <= 3 for noun_index in noun_positions):
                number = _NUMBER_WORDS.get(number_match.group(), number_match.group())
                quantities.append((number, number_match.start(), normalized))

    distinct = {quantity for quantity, _, _ in quantities}
    if len(distinct) <= 1:
        return

    ordered = sorted(quantities, key=lambda item: item[1])
    latest_value, latest_offset, latest_clause = ordered[-1]
    correction_precedes_latest = bool(
        _CORRECTION_CUE.search(latest_clause[:latest_offset])
    )
    requirement_numbers = _numbers(requirement_text)
    evidence_numbers = _numbers(evidence)
    if (
        not correction_precedes_latest
        or latest_value not in requirement_numbers
        or latest_value not in evidence_numbers
    ):
        raise ContractValidationError(
            "Conflicting quantities must remain unresolved unless explicitly corrected"
        )
