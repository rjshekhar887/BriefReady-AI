"""Conservative, offline decision rules. Never execute or re-prompt with answers."""

import re
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field

from app.engines.brief.questions import (
    _DATE_PATTERN,
    _EXCLUDED_FEATURES,
    _decision_dimension,
    _is_conflict,
    _page_counts,
    generate_clarification_questions,
)
from app.engines.requirements.evidence import (
    _NEGATION_CUE,
    _PROMPT_INJECTION_CUE,
    _content_tokens,
)
from app.schemas.models import (
    AnalysisResult,
    ClarificationQuestion,
    ContractModel,
    Kind,
    NonBlank,
    Requirement,
    RequirementGroups,
)


class Answer(ContractModel):
    question_id: Annotated[NonBlank, Field(max_length=64)]
    answer: Annotated[NonBlank, Field(max_length=1000)]


class Decision(ClarificationQuestion):
    answer: str | None = None
    source: Literal["client_answer"] = "client_answer"
    status: Literal["unanswered", "unresolved", "conflict", "resolved"] = "unanswered"
    explanation: str = "Awaiting a client decision."
    conflict_ids: list[str] = Field(default_factory=list)


UNCERTAIN = re.compile(
    r"\?|\b(maybe|possibly|might|could|would|perhaps|if|unless|depending|pending|"
    r"subject to|undecided|unsure|unconfirmed|unclear|tbc|tbd|unknown|later|"
    r"optional|probably|consider|but|or|except|tentative|around|roughly|future|suggest|propose|when|after|before|"
    r"not sure|not decided|not finalized|not confirmed|yet|may(?!\s+\d))\b",
    re.IGNORECASE,
)
INCLUDE = re.compile(
    r"^(?:yes[,!]?\s+)?(?:please\s+)?(?:include|add|implement|build|enable|require|use|support)\s+",
    re.IGNORECASE,
)
EXCLUDE = re.compile(
    r"^(?:no[,!]?\s+)?(?:please )?(?:exclude|omit|remove|disable|(?:do not|don't) (?:include|add|enable)|no)\s+",
    re.IGNORECASE,
)
PLATFORM = r"(?:aws|azure|gcp|google cloud|vercel|render|netlify|digitalocean|shared hosting|client hosting)"
OWNER = r"(?:(?:the |our )?(?:client|college|customer|developer|agency|vendor|team|university|company)(?: team)?|we)"
HOSTING = rf"{OWNER} (?:will |shall )?(?:provide|manage|own|maintain|handle|pay for|host)(?: and (?:provide|manage|own|maintain|pay for))? (?:the |our )?(?:{PLATFORM} )?(?:hosting(?: account| infrastructure)?|account|website|site|project|it)(?: on {PLATFORM})?"
MONEY = r"(?:₹|\$|€|£|INR|USD|EUR|GBP)\s*(?:[1-9]\d{0,2}(?:,\d{3})+|[1-9]\d?(?:,\d{2})+,\d{3}|[1-9]\d*|0)(?:\.\d{1,2})?(?!\d|[.,]\d)"
GENERIC = _content_tokens(
    "yes please initial first release version launch phase v1 mvp final finalized finalization confirmation tracking feature functionality requested based"
)

_PAYMENT_PROVIDER = re.compile(
    r"\b(Stripe|PayPal|Razorpay|Adyen|Braintree|Square|Worldpay|"
    r"Checkout\.com|Authorize\.net)\b",
    re.IGNORECASE,
)
_PAYMENT_SCOPE = re.compile(
    r"\b(?:online\s+)?payments?\b|\bpayment (?:gateway|provider|processor)\b",
    re.IGNORECASE,
)
_PAYMENT_REQUIRED = re.compile(
    r"\b(?:required|mandatory|must (?:include|support|use)|include(?:d)?|enabled?)\b",
    re.IGNORECASE,
)
_PAYMENT_EXCLUDED = re.compile(
    r"\b(?:exclude(?:d)?|omit(?:ted)?|not included|must not|do not include|disable(?:d)?)\b",
    re.IGNORECASE,
)


def _payment_gateway_conflict(item: Requirement) -> str | None:
    source = f"{item.text} {item.evidence or ''}"
    providers = {match.group(0) for match in _PAYMENT_PROVIDER.finditer(source)}
    if (
        len(providers) != 1
        or not _PAYMENT_SCOPE.search(source)
        or not _PAYMENT_REQUIRED.search(source)
        or not _PAYMENT_EXCLUDED.search(source)
    ):
        return None
    return next(iter(providers))


def _payment_gateway_answer(item: Requirement, value: str) -> str | None:
    provider = _payment_gateway_conflict(item)
    directive = feature_directive(value)
    if not provider or not directive:
        return None
    negative, subject = directive
    if not any(
        match.group(0).casefold() == provider.casefold()
        for match in _PAYMENT_PROVIDER.finditer(subject)
    ):
        return None
    allowed = topic(provider) | {
        "online", "payment", "payments", "gateway", "provider", "processor",
        "processing", "transaction", "transactions",
    }
    terms = topic(subject)
    if not terms or not terms <= allowed:
        return None
    return "exclusion" if negative else "decision"


def feature_subject(text: str) -> str:
    """Remove status wording from model labels, never from evidence or client answers."""
    optional = re.fullmatch(
        r"we (?:might|may) (?:need|want|add|include|introduce|support) ([\w -]+?)(?:\s+later)?,\s+but (?:that|this|it) "
        r"has not (?:yet )?been (?:finalized|decided|confirmed)\.?",
        text.strip(), re.IGNORECASE,
    )
    if optional:
        return optional.group(1)
    subject = re.sub(
        r"^(?:whether to include|(?:potential |possible )?inclusion of|optional|possible|potential) ",
        "",
        text.strip(),
        flags=re.IGNORECASE,
    )
    return re.sub(
        r"\s+(?:(?:needs?|requires?) (?:finalization|confirmation)|"
        r"(?:(?:is|are|remains?) (?:still )?|(?:has|have) )?(?:undecided|unconfirmed|optional|"
        r"not (?:yet |been |been fully )?(?:finalized|confirmed|decided))|"
        r"(?:may|might) be (?:needed|required))[.?!]*$",
        "",
        subject,
        flags=re.IGNORECASE,
    ).rstrip(".?")


def question_groups(base: AnalysisResult):
    # V1 may group "hosting provider" and "hosting owner" under provision.
    # Split independent decisions before assigning stable review IDs.
    items = {r.id: r for r in base.requirements.unclear + base.requirements.missing}
    index = 0
    for question in generate_clarification_questions(base):
        parts: dict[str, list[str]] = {}
        for rid in question.requirement_ids:
            title = items[rid].text
            if re.search(r"\bhosting (?:platform|provider)\b", title, re.IGNORECASE):
                key = "platform"
            elif re.search(r"\bhosting (?:responsibilit\w+|owner\w*)\b", title, re.IGNORECASE):
                key = "owner"
            else:
                key = "default"
            parts.setdefault(key, []).append(rid)
        for references in parts.values():
            index += 1
            yield question.model_copy(
                update={"id": f"Q-{index:03d}", "requirement_ids": references}
            )


def _detail_prompt(label: str, subjects: set[str]) -> str | None:
    """Keep the signed extraction intact and ask only for outstanding settings."""
    match = re.fullmatch(
        r"(.+?) (?:(?:is|are) undecided|remains? open|needs? confirmation|"
        r"(?:has|have) not (?:yet )?been (?:decided|defined|finalized))\.?",
        label.strip(),
        re.IGNORECASE,
    )
    if not match or not re.search(
        r"\b(?:rules|limits|settings|details|criteria|formats|thresholds|requirements|"
        r"responsibilities|hours|period|model|provider)\b",
        match[1],
        re.IGNORECASE,
    ):
        return None

    # Only subtract whole labels asked by a separate question. Shared words
    # (support hours vs. support period) do not establish equivalence.
    subject = match[1]
    parts = re.split(r",\s+(?:and\s+)?|\s+and\s+", subject, flags=re.IGNORECASE)
    remaining = [p for p in parts if p.casefold() not in subjects]
    if 0 < len(remaining) < len(parts):
        subject = " and ".join(remaining)
    if re.fullmatch(r"(?:the )?hosting (?:platform|provider)", subject, re.IGNORECASE):
        return "Which hosting platform should we use?"
    subject = re.sub(r"^The ", "the ", subject)
    return f"Could you specify {subject}?"


def _tentative_prompt(item: Requirement) -> str | None:
    # Preserve the client's timing and funding qualifiers in the question.
    label = item.text.strip().removesuffix(".")
    budget = re.fullmatch(
        r"([\w -]+) (?:may|might) be added depending on ((?:the |our )?(?:remaining )?budget)",
        label,
        re.IGNORECASE,
    )
    if budget:
        return f"Should we add {budget[1]} if {budget[2]} allows?"
    if item.category not in {"scope", "functionality"}:
        return None
    clause = re.fullmatch(
        r"we (?:might|may) ((?:add|include|introduce|support) [^.!?]+)",
        (item.evidence or "").strip().removesuffix("."),
        re.IGNORECASE,
    )
    if (
        clause
        and label.casefold() in (clause[0].casefold(), clause[1].casefold())
        and not re.search(
            r",\s+but (?:that|this|it) has not (?:yet )?been (?:finalized|decided|confirmed)$",
            clause[0],
            re.IGNORECASE,
        )
    ):
        return f"Should we {clause[1]}?"
    considering = re.fullmatch(r"we are considering ([\w -]+)", label, re.IGNORECASE)
    if considering:
        return f"Should we include {considering[1]} in the initial release?"
    return None


def questions_for(base: AnalysisResult) -> list[Decision]:
    items = {r.id: r for r in base.requirements.unclear + base.requirements.missing}
    decisions = []
    groups = list(question_groups(base))
    subjects = {items[q.requirement_ids[0]].text.strip().rstrip(".").casefold() for q in groups}
    for q in groups:
        item = items[q.requirement_ids[0]]
        text = q.text
        # A reason like "no provider specified" can look like an ownership
        # question to the v1 heuristic. Prefer the named decision itself.
        if re.search(r"\bhosting (?:platform|provider)\b", item.text, re.IGNORECASE):
            text = "Which hosting platform should we use?"
        elif re.search(r"\bhosting (?:responsibilit\w+|owner\w*)\b", item.text, re.IGNORECASE):
            text = "Who will provide and manage the hosting account?"
        payment_provider = _payment_gateway_conflict(item)
        if payment_provider:
            source = f"{item.text} {item.evidence or ''}"
            scope = (
                "in the initial release"
                if re.search(r"\b(?:initial|first) release\b", source, re.I)
                else "at launch"
            )
            text = (
                f"Should online payments through {payment_provider} be included {scope}, "
                "or excluded?"
            )
        if (
            item.category in {"scope", "functionality", "technical"}
            and not _is_conflict(item)
            and re.search(
                r"\b(might|maybe|may want|may need|optional|possibly|undecided|not (?:been )?finalized)\b",
                item.evidence or "",
                re.IGNORECASE,
            )
        ):
            text = f"Should we include {feature_subject(item.text)} in the initial release?"
        # Ask for the unsettled settings instead of re-opening confirmed scope.
        if not _is_conflict(item):
            text = _detail_prompt(item.text, subjects) or _tentative_prompt(item) or text
            quote = item.evidence or ""
            if not _tentative_prompt(item) and re.search(r"\b(?:provided|only (?:be included )?if|depending on|subject to)\b", quote, re.I):
                text = f"How should we handle this condition — “{quote}”?"
            elif re.search(r"\b(?:have|has) not (?:yet )?been confirmed\b", item.text, re.I):
                text = f"Can you confirm the outstanding details — “{item.text}”?"
        decisions.append(Decision(**{**q.model_dump(), "text": text}))
    # A known base budget can suppress distinct open funding decisions in v1.
    asked = {rid for q in decisions for rid in q.requirement_ids}
    for rid, item in items.items():
        if rid not in asked and item.category == "budget":
            decisions.append(Decision(
                id=f"Q-{len(decisions)+1:03d}", priority="high", requirement_ids=[rid],
                text=f"What funding is approved for “{item.text}”?",
            ))
    return decisions


def topic(text: str) -> set[str]:
    words = _content_tokens(text.lower()) - GENERIC
    for name, pattern in _EXCLUDED_FEATURES.items():
        if pattern.search(text):
            words.add(name)
    return words


def normalize(value: str) -> str:
    # Only normalize for matching. Preserve the client's exact words as evidence.
    value = " ".join(value.split()).removesuffix(".").strip()
    value = value.replace("’", "'").replace("‑", "-").replace("–", "-")
    value = re.sub(r"^we'll ", "We will ", value, flags=re.IGNORECASE)
    return re.sub(
        r"\b(\d{1,2})(?:st|nd|rd|th)\b(?=,? (?:[A-Za-z]+ )?\d{4}\b)",
        r"\1",
        value,
        flags=re.IGNORECASE,
    )


def feature_directive(value: str) -> tuple[bool, str] | None:
    value = re.sub(
        r" (?:in|for|at|from) (?:the )?(?:initial release|first release|launch|v1|mvp|phase (?:one|1)|version (?:one|1))$",
        "",
        value,
        flags=re.IGNORECASE,
    )
    directive = EXCLUDE.match(value) or INCLUDE.match(value)
    if directive:
        return directive.re is EXCLUDE, value[directive.end() :]
    passive = re.fullmatch(
        r"(.+?) (?:is|are|must be|should be|will be) (required|included|excluded|not included|out of scope)",
        value,
        re.IGNORECASE,
    )
    if passive:
        return passive[2].lower() not in {"required", "included"}, passive[1]
    return None


def amounts(value: str) -> set[tuple[str, Decimal]]:
    result = set()
    for match in re.finditer(MONEY, value, re.IGNORECASE):
        currency = match[0].split()[0][:3] if match[0][0].isalpha() else match[0][0]
        code = {"₹": "INR", "$": "USD", "€": "EUR", "£": "GBP"}.get(currency, currency.upper())
        result.add((code, Decimal(match[0][len(currency) :].replace(",", "").strip())))
    return result


def dates(value: str) -> set[str]:
    result = set()
    for match in _DATE_PATTERN.finditer(value):
        for fmt in ("%Y-%m-%d", "%B %d %Y", "%b %d %Y", "%d %B %Y", "%d %b %Y"):
            try:
                result.add(datetime.strptime(match[0].replace(",", ""), fmt).date().isoformat())
                break
            except ValueError:
                continue
    return result


def conflicts(answer: str, confirmed: list[Requirement]) -> list[str]:
    """Compare explicit commitments, never just a common noun or a numeric prefix."""
    answer = normalize(answer)
    negative, subject = feature_directive(answer) or (False, answer)
    targets = topic(subject) - {"online", "native", "system", "live", "based"}
    money, deadlines = amounts(answer), dates(answer)
    platforms = set(re.findall(rf"\b{PLATFORM}\b", answer.casefold()))
    ids = []
    for r in confirmed:
        existing = topic(r.text) - {"online", "native", "system", "live", "based"}
        shared = targets & existing
        same = bool(shared) and (
            targets <= existing
            or existing <= targets
            or len(shared) >= 2
            or bool(shared & _EXCLUDED_FEATURES.keys())
        )
        if r.category in {"deployment", "responsibility"} and platforms:
            previous = set(re.findall(rf"\b{PLATFORM}\b", r.text.casefold()))
            if previous and previous.isdisjoint(platforms):
                ids.append(r.id)
                continue
        if r.category in {"deployment", "responsibility"} and "hosting" in shared:
            parties = (r"\b(client|we|college|customer)\b", r"\b(developer|agency|vendor)\b")
            if any(
                re.search(a, r.text, re.IGNORECASE) and re.search(b, answer, re.IGNORECASE)
                for a, b in (parties, parties[::-1])
            ):
                ids.append(r.id)
                continue
        if (
            same
            and (r.kind == "exclusion") != negative
            or r.category == "budget"
            and money
            and money - amounts(r.text)
            or r.category == "timeline"
            and deadlines
            and deadlines - dates(normalize(r.text))
        ):
            ids.append(r.id)
    return ids


def concrete_date(value: str) -> bool:
    value = re.sub(
        r"^(?:the )?(?:deadline|deliver by|due by|delivery date|by)(?: is|:)?\s+",
        "",
        value,
        flags=re.IGNORECASE,
    )
    for fmt in ("%Y-%m-%d", "%B %d %Y", "%b %d %Y", "%d %B %Y", "%d %b %Y"):
        try:
            datetime.strptime(value.replace(",", ""), fmt)
            return True
        except ValueError:
            continue
    return False


def classify(item: Requirement, question: Decision, value: str) -> Kind | None:
    """Accept only whole, concrete statements. A matching keyword alone is insufficient."""
    payment_kind = _payment_gateway_answer(item, value)
    if payment_kind:
        return payment_kind
    dimension = _decision_dimension(item)
    if (_is_conflict(item) and "page" in question.text.lower()) or dimension == "scope.page_count":
        if re.fullmatch(r"(?:use |include |build )?[1-9]\d{0,3} pages?", value, re.IGNORECASE):
            counts = _page_counts(item.evidence or "")
            if not counts or _page_counts(value)[0] in counts:
                return "constraint"
        return None
    if dimension == "scope.page_names":
        page = r"(?:home|about|contact|blog|shop|cart|checkout|services|faq|portfolio|pricing|products?)"
        if re.fullmatch(rf"(?:include )?{page}(?:(?:, |,? and ){page})+", value, re.IGNORECASE):
            return "constraint"
    if dimension == "dashboard.capabilities" and re.fullmatch(
        r"(?:admins?|administrators?) (?:can|must|will) (?:manage|export|create|edit|view|delete|approve) (?:orders|products|events|users|reports|participants)",
        value,
        re.IGNORECASE,
    ):
        return "deliverable"
    if dimension == "acceptance.criteria" and re.fullmatch(
        r"(?:all )?(?:tests|acceptance tests|automated tests) must pass|"
        r"(?:the )?(?:page|site|website|app) must load (?:within|in under) [1-9]\d? seconds?",
        value,
        re.IGNORECASE,
    ):
        return "constraint"
    if (
        item.category in {"functionality", "scope"} or question.text.startswith("Should we include")
    ) and (item.evidence or item.kind == "deliverable"):
        directive = feature_directive(value)
        if not directive:
            return None
        negative, subject = directive
        # The evidence tokenizer deliberately drops number words and many
        # qualifiers. Reject scheduling and polarity changes before tokenizing.
        if re.search(
            r"\b(?:phase|version|release|launch|v1|next|second|third|delay|skip|pending|exclude|remove|disable|omit|include|add|enable|don't|won't|can't|should|must|may|yes)\b",
            subject,
            re.IGNORECASE,
        ):
            return None
        if _NEGATION_CUE.search(subject) or re.search(
            r"\b(?:and|instead|also|plus)\b|[,;]", subject, re.IGNORECASE
        ):
            return None
        if re.search(
            r"\b(?:not|no|only|never|more|less|instead|rather|without|cancel|avoid|defer|unless)\b|[.!<>]",
            subject,
            re.IGNORECASE,
        ) or re.search(r"\d", re.sub(r"\bv1\b", "", subject, flags=re.IGNORECASE)):
            return None
        terms = topic(subject)
        feature = topic(feature_subject(item.text))
        supported = feature | topic(item.evidence or "")
        if (
            terms
            and terms <= supported
            and terms & feature
            and (feature & topic(item.evidence or item.text)) <= terms
        ):
            return "exclusion" if negative else "deliverable"
        return None
    if _NEGATION_CUE.search(value):
        return None
    if (
        (dimension == "budget.amount" or (item.category == "budget" and _is_conflict(item)))
        and any(n > 0 for _, n in amounts(value))
        and re.fullmatch(
            rf"(?:(?:our |the )?(?:maximum |project )?budget(?: is|:)? )?{MONEY}",
            value,
            re.IGNORECASE,
        )
    ):
        return "constraint"
    if (
        dimension == "timeline.deadline" or (item.category == "timeline" and _is_conflict(item))
    ) and concrete_date(value):
        return "constraint"
    if "hosting" in question.text.lower() or dimension.startswith("deployment."):
        value = re.sub(r"^please ", "", value, flags=re.IGNORECASE)
        owner = re.fullmatch(HOSTING, value, re.IGNORECASE)
        platform = re.search(rf"\b{PLATFORM}\b", value, re.IGNORECASE)
        if question.text.lower().startswith("who "):
            return (
                "decision"
                if owner and re.search("hosting|account|host ", value, re.IGNORECASE)
                else None
            )
        if (owner and platform) or re.fullmatch(
            rf"(?:(?:deploy|host|use)(?: it| the project)?(?: on| to)? )?{PLATFORM}",
            value,
            re.IGNORECASE,
        ):
            return "decision"
    if dimension == "payment.gateway" and re.fullmatch(
        r"(?:use )?(?:Stripe|PayPal|Razorpay|Adyen|Braintree|Square)", value, re.IGNORECASE
    ):
        return "decision"
    if dimension.startswith("responsibility.content") and re.fullmatch(
        rf"{OWNER} will (?:supply|provide|write) (?:the |all )?(?:website )?(?:text|copy|images|content|graphics)",
        value,
        re.IGNORECASE,
    ):
        if dimension.endswith("images") and not re.search("images|graphics", value, re.IGNORECASE):
            return None
        if dimension.endswith("text") and not re.search("text|copy", value, re.IGNORECASE):
            return None
        return "decision"
    if dimension == "design.palette" and re.fullmatch(
        r"(?:use )?(?:blue|green|red|teal|navy|black) and white", value, re.IGNORECASE
    ):
        return "decision"
    if dimension == "design.style" and re.fullmatch(
        r"(?:use )?(?:a )?(?:minimalist|classic|flat|blue|red|green|white|black|navy|teal)(?: and (?:white|black|blue))?(?: style| palette| design)?",
        value,
        re.IGNORECASE,
    ):
        return "decision"
    return None


def resolve(
    base: AnalysisResult, answers: dict[str, str]
) -> tuple[RequirementGroups, list[Decision]]:
    decisions = questions_for(base)
    if answers.keys() - {q.id for q in decisions}:
        raise ValueError("Unknown question")
    groups = base.requirements.model_copy(deep=True)
    open_items = {r.id: r for r in groups.unclear + groups.missing}
    resolved: dict[str, Requirement] = {}
    for q in decisions:
        if q.id not in answers:
            continue
        q.answer = answers[q.id]
        value = normalize(q.answer)
        items = [open_items[rid] for rid in q.requirement_ids]
        q.status = "unresolved"
        q.explanation = "Give one explicit, unconditional decision about the question. Include the subject and action."
        if not value or _PROMPT_INJECTION_CUE.search(value):
            continue
        q.conflict_ids = conflicts(value, groups.confirmed)
        polarity = re.sub(
            r"\b(?:do not|don't|never) (?:include|add|enable)\b",
            "exclude",
            value,
            flags=re.IGNORECASE,
        )
        positive = re.search(r"\b(include|add|enable|yes)\b", polarity, re.IGNORECASE)
        negative = re.search(r"\b(exclude|omit|remove|disable|no|never)\b", polarity, re.IGNORECASE)
        if (
            q.conflict_ids
            or len(_page_counts(value)) > 1
            or len(amounts(value)) > 1
            or len(dates(value)) > 1
            or (positive and negative)
        ):
            q.status = "conflict"
            q.explanation = "Check the answer against existing commitments or opposing instructions before changing scope."
            continue
        if UNCERTAIN.search(value):
            q.explanation = (
                "The answer introduces a condition or another choice. Confirm one final option."
            )
            continue
        kinds = [classify(item, q, value) for item in items]
        if not all(kinds):
            continue
        q.status = "resolved"
        q.explanation = "Explicit client decision recorded separately from the original request."
        for item, kind in zip(items, kinds):
            statement = q.answer.strip().removesuffix(".").strip()
            if kind in ("decision", "constraint") and len(value.split()) <= 3:
                statement = f"{item.category.capitalize()} — {statement}"
            resolved[item.id] = item.model_copy(
                update={
                    "text": statement,
                    "kind": kind,
                    "reason": f"Confirmed by client answer {q.id}.",
                }
            )
    # Detect reversals between independently submitted answers too. Stage all
    # decisions first so request ordering never determines which side wins.
    disputed = set()
    for q in decisions:
        if q.status != "resolved":
            continue
        others = [r for rid, r in resolved.items() if rid not in q.requirement_ids]
        q.conflict_ids = conflicts(q.answer.strip(), others)
        if q.conflict_ids:
            disputed.update(q.conflict_ids + q.requirement_ids)
    for q in decisions:
        if disputed.intersection(q.requirement_ids):
            q.status = "conflict"
            q.explanation = "Client answers disagree. Review both decisions before confirming."
    groups.confirmed.extend(r for rid, r in resolved.items() if rid not in disputed)
    accepted = resolved.keys() - disputed
    groups.unclear = [r for r in groups.unclear if r.id not in accepted]
    groups.missing = [r for r in groups.missing if r.id not in accepted]
    return groups, decisions
