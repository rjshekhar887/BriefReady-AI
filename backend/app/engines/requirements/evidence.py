"""Deterministic evidence integrity and conservative semantic checks."""

import re

from app.core.errors import ContractValidationError


_STOP_WORDS = {
    "a", "an", "and", "as", "at", "be", "build", "by", "for", "from", "have",
    "in", "it", "of", "or", "the", "to", "with", "create", "implement",
}
_UNCLEAR_SHORT_EVIDENCE = {
    "asap", "soon", "quickly", "modern", "modern-looking", "scalable", "scale",
    "flexible", "fast", "good", "nice", "simple", "tbd", "to be decided",
}
_CONDITIONAL_TERMS = (
    " if ",
    " unless ",
    " maybe ",
    " might ",
    " could ",
    " optional",
    " optionally",
    " possibly ",
    " perhaps ",
    " subject to ",
    " depending on ",
)
_NEGATION_PATTERN = re.compile(r"\b(?:no|not|never|without|exclude|excluded)\b", re.IGNORECASE)


def verify_exact_evidence(request_text: str, evidence: str | None, kind: str) -> None:
    if evidence is None:
        raise ContractValidationError("Evidence must be a nonempty string for confirmed and unclear items")
    if not evidence or evidence not in request_text:
        raise ContractValidationError("Evidence must be an exact original source substring")


def verify_missing_evidence(evidence: str | None) -> None:
    if evidence is not None:
        raise ContractValidationError("Missing requirement evidence must be null")


def verify_semantic_support(
    text: str,
    evidence: str,
    kind: str,
    classification: str,
) -> None:
    evidence_lower = evidence.lower()
    text_lower = text.lower()

    text_numbers = set(re.findall(r"\d+(?:[./,-]\d+)*(?:st|nd|rd|th)?", text_lower))
    evidence_numbers = set(re.findall(r"\d+(?:[./,-]\d+)*(?:st|nd|rd|th)?", evidence_lower))
    if text_numbers and not text_numbers <= evidence_numbers:
        raise ContractValidationError("Evidence does not preserve requirement numbers")

    text_tokens = {
        token for token in re.findall(r"[a-z0-9]+", text_lower)
        if len(token) > 2 and token not in _STOP_WORDS
    }
    evidence_tokens = {
        token for token in re.findall(r"[a-z0-9]+", evidence_lower)
        if len(token) > 2 and token not in _STOP_WORDS
    }
    if (
        text_tokens
        and evidence_lower not in _UNCLEAR_SHORT_EVIDENCE
        and not (text_tokens & evidence_tokens)
        and not text_numbers
    ):
        raise ContractValidationError("Evidence does not semantically support requirement text")

    if classification == "confirmed" and any(term in f" {evidence_lower} " for term in _CONDITIONAL_TERMS):
        raise ContractValidationError("Conditional evidence must not be classified as confirmed")

    text_is_negated = bool(_NEGATION_PATTERN.search(text_lower))
    if kind == "exclusion" or text_is_negated:
        if not _NEGATION_PATTERN.search(evidence_lower):
            raise ContractValidationError("Exclusion evidence must preserve the negation")
