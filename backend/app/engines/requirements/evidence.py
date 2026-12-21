"""Deterministic evidence integrity and conservative semantic checks."""

import re

from app.core.errors import ContractValidationError


_NEGATION_TERMS = (
    "no ",
    "do not ",
    "don't ",
    "never ",
    "without ",
    "exclude ",
    "excluded ",
    "not include ",
)
_STOP_WORDS = {
    "a", "an", "and", "as", "at", "be", "build", "by", "for", "from", "have",
    "in", "it", "of", "or", "the", "to", "with", "create", "implement",
}
_UNCLEAR_SHORT_EVIDENCE = {
    "asap", "soon", "quickly", "modern", "modern-looking", "scalable", "scale",
    "flexible", "fast", "good", "nice", "simple", "tbd", "to be decided",
}


def verify_exact_evidence(request_text: str, evidence: str | None, kind: str) -> None:
    if evidence is None:
        raise ContractValidationError("Evidence must be a nonempty string for confirmed and unclear items")
    if not evidence or evidence not in request_text:
        raise ContractValidationError("Evidence must be an exact original source substring")


def verify_missing_evidence(evidence: str | None) -> None:
    if evidence is not None:
        raise ContractValidationError("Missing requirement evidence must be null")


def verify_semantic_support(text: str, evidence: str, kind: str) -> None:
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

    text_is_negated = any(term in text_lower for term in _NEGATION_TERMS)
    if kind == "exclusion" or text_is_negated:
        if not any(term in evidence_lower for term in _NEGATION_TERMS):
            raise ContractValidationError("Exclusion evidence must preserve the negation")
