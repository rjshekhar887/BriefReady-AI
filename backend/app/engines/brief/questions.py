"""Create contextual, deterministic clarification questions."""

import re
from collections.abc import Iterable

from app.engines.brief.prioritizer import priority_for, prioritize_questions
from app.schemas.models import (
    AnalysisResult,
    ClarificationQuestion,
    Requirement,
)

_DATE_PATTERN = re.compile(
    r"\b\d{4}-\d{2}-\d{2}\b"
    r"|\b\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?\b"
    r"|\b\d{1,2}\s+(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|"
    r"apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|"
    r"sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
    r"\s+\d{4}\b"
    r"|\b(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|"
    r"jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|"
    r"nov(?:ember)?|dec(?:ember)?)\s+\d{1,2},?\s+\d{4}\b"
    r"|\b(?:within|in)\s+\d+\s+(?:business\s+)?(?:day|week|month)s?\b",
    re.I,
)
_CURRENCY_AMOUNT = re.compile(
    r"(?:\b(?:INR|USD|EUR|GBP|CAD|AUD|JPY)\s*|[₹$€£]\s*)[\d,.]+"
    r"|\b[\d,.]+\s*(?:INR|USD|EUR|GBP|CAD|AUD|JPY|₹|\$|€|£)\b",
    re.I,
)

_CONFLICT_TERMS = re.compile(
    r"\b(conflict\w*|contradict\w*|incompatible|versus)\b|\bvs\.?\b",
    re.I,
)
_NUMERIC_PAGE_COUNT = re.compile(r"\b(\d+)(?:\s*-\s*|\s+)pages?\b", re.I)
_WORD_PAGE_COUNT = re.compile(
    r"\b(one|two|three|four|five|six|seven|eight|nine|ten)"
    r"(?:\s*-\s*|\s+)pages?\b",
    re.I,
)
_NUMBER_WORDS = {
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
}
_DIGIT_WORDS = {value: key for key, value in _NUMBER_WORDS.items()}
_PAGE_NAMES = {
    "about",
    "blog",
    "cart",
    "checkout",
    "contact",
    "faq",
    "home",
    "landing",
    "portfolio",
    "pricing",
    "product",
    "services",
    "shop",
}
_EXCLUDED_FEATURES = {
    "login": re.compile(
        r"\b(log[ -]?in|sign[ -]?in|authentication|user accounts?)\b", re.I
    ),
    "payment": re.compile(
        r"\b(payments?|payment processing|checkout|transactions?)\b", re.I
    ),
    "dashboard": re.compile(r"\b(admin|administrator) dashboard\b", re.I),
    "search": re.compile(r"\b(search|site search)\b", re.I),
}
_PRIORITY_RANK = {"high": 0, "medium": 1, "low": 2}


def _source_text(requirement: Requirement) -> str:
    return " ".join(
        part
        for part in (requirement.text, requirement.reason, requirement.evidence or "")
        if part
    )


def _normalized(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().casefold()


def _is_negated_or_unresolved(text: str) -> bool:
    return bool(
        re.search(
            r"\b(no|not|never|without|cannot|can't|won't|will not|"
            r"doesn't|does not|isn't|is not|aren't|are not|tbd|unknown|"
            r"unspecified|undecided|unresolved|to be confirmed|not yet)\b",
            text,
            re.I,
        )
    )


def _is_conflict(requirement: Requirement) -> bool:
    text = _source_text(requirement)
    return bool(
        _CONFLICT_TERMS.search(text)
        or (
            requirement.category == "scope"
            and len(_page_counts(text)) > 1
        )
    )


def _page_counts(text: str) -> list[str]:
    matches = [match.group(1) for match in _NUMERIC_PAGE_COUNT.finditer(text)]
    matches.extend(
        _NUMBER_WORDS[match.group(1).casefold()]
        for match in _WORD_PAGE_COUNT.finditer(text)
    )
    return list(dict.fromkeys(matches))


def _has_page_count_decision(requirement: Requirement) -> bool:
    text = _source_text(requirement).casefold()
    return bool(
        _page_counts(text)
        or re.search(r"\b(page count|number of pages|how many pages)\b", text)
    )


def _has_page_names_decision(requirement: Requirement) -> bool:
    text = _source_text(requirement).casefold()
    return bool(
        re.search(
            r"\b(page names?|which pages|pages? to include|required pages?|"
            r"list of pages)\b",
            text,
        )
        or (
            re.search(r"\bpages?\b", text)
            and _extract_page_names(text)
        )
    )


def _is_account_ownership_decision(text: str) -> bool:
    return bool(
        re.search(r"\b(account|hosting)\b", text)
        and re.search(
            r"\b(owner(?:ship)?|own(?:s|ed|ing)?|provid\w*|manag\w*|maintain\w*)\b",
            text,
        )
    )


def _decision_dimension(requirement: Requirement) -> str:
    """Return a narrow decision key, never just a broad category or feature."""
    text = _source_text(requirement).casefold()

    if _is_conflict(requirement):
        return f"conflict:{_normalized(requirement.text)}"
    if re.search(r"\b(payment schedule|installments?|payment milestones?)\b", text):
        return "budget.payment_schedule"
    if re.search(r"\b(milestones?|review dates?|review schedule)\b", text):
        return "timeline.milestones"
    if _is_account_ownership_decision(text):
        return "deployment.account_ownership"
    if re.search(r"\b(images?|graphics|visual assets?)\b", text) and (
        requirement.category in {"responsibility", "content"}
        or re.search(r"\b(suppl(?:y|ies|ied)|provid(?:e|es|ed)|responsib)\w*\b", text)
    ):
        return "responsibility.content_images"
    if re.search(r"\b(website text|copy|written content)\b", text) and (
        requirement.category in {"responsibility", "content"}
        or re.search(r"\b(suppl(?:y|ies|ied)|provid(?:e|es|ed)|responsib)\w*\b", text)
    ):
        return "responsibility.content_text"
    if requirement.category == "responsibility" and re.search(
        r"\bcontent\b", text
    ):
        return "responsibility.content"
    if re.search(r"\b(gateway|payment provider|payment processor)\b", text):
        return "payment.gateway"
    if "payment" in text and re.search(
        r"\b(stripe|paypal|razorpay|adyen|authorize\.net|"
        r"square|braintree|worldpay|checkout\.com)\b",
        text,
    ):
        return "payment.gateway"
    if re.search(r"\b(dashboard|administrators?|admins)\b", text) and re.search(
        r"\b(functionality|capabilit\w*|feature|manage|support|what can|"
        r"administrators? (?:do|need|must)|create|edit|delete|view|approve|"
        r"update|publish|moderate|export|configure)\b",
        text,
    ):
        return "dashboard.capabilities"
    if re.search(r"\b(reference designs?|design references?|inspiration|"
                 r"design examples?|visual references?)\b", text):
        return "design.references"
    if re.search(r"\b(color scheme|colour scheme|color palette|colour palette)\b", text):
        return "design.palette"
    if _has_page_names_decision(requirement):
        return "scope.page_names"
    if _has_page_count_decision(requirement):
        return "scope.page_count"
    if requirement.category == "budget" or re.search(
        r"\b(project budget|total budget|budget amount|project cost)\b", text
    ):
        return "budget.amount"
    # A delivery date does not establish the duration of a separate service.
    if requirement.category == "timeline" and re.search(
        r"\b(duration|period|retention|frequency|interval)\b", requirement.text, re.I
    ):
        return f"duration:{_normalized(requirement.text)}"
    if requirement.category == "timeline" or re.search(
        r"\b(deadline|delivery date|due date|deliver by|asap)\b", text
    ):
        return "timeline.deadline"
    if requirement.category == "deployment" or re.search(
        r"\b(hosting platform|where should .* deploy|deploy to)\b", text
    ):
        return "deployment.platform"
    if requirement.category == "design" and re.search(r"\b(style|visual)\b", text):
        return "design.style"
    if requirement.category == "acceptance":
        return "acceptance.criteria"
    if requirement.category == "responsibility":
        return f"responsibility:{_normalized(requirement.text)}"
    if requirement.category == "technical" and "payment" in text:
        return "payment.implementation"
    if requirement.category == "functionality" and "dashboard" in text:
        return "dashboard.feature"

    subject = re.sub(
        r"^(?:confirm|define|specify|select|choose|resolve|provide|identify|"
        r"which|what|who)\s+",
        "",
        requirement.text,
        flags=re.I,
    )
    subject = re.sub(r"^(?:the|a|an)\s+", "", subject, flags=re.I)
    return f"{requirement.category}:{_normalized(subject)}"


def _extract_page_names(text: str) -> set[str]:
    lowered = text.casefold()
    list_match = re.search(
        r"\b(?:pages?\s+(?:include|are|:)|"
        r"(?:include|including|with|have)\s+(?:the\s+following\s+)?"
        r"(?:pages?\s+)?)([^.;]+)",
        lowered,
    )
    list_text = list_match.group(1) if list_match else ""
    return {
        name
        for name in _PAGE_NAMES
        if (
            re.search(
                rf"\b{re.escape(name)}\b\s+(?:page|pages)\b"
                rf"|\b(?:page|pages)\s+(?:for\s+)?{re.escape(name)}\b",
                lowered,
            )
            or re.search(rf"\b{re.escape(name)}\b", list_text)
        )
    }


def _has_concrete_page_names(
    requirement: Requirement, requested_count: str | None
) -> bool:
    text = _source_text(requirement)
    if _is_negated_or_unresolved(text):
        return False
    names = _extract_page_names(text)
    if not names:
        return False
    if requested_count is None:
        return True
    return len(names) >= int(requested_count)


def _has_concrete_budget(requirement: Requirement) -> bool:
    text = _source_text(requirement)
    if _is_negated_or_unresolved(text):
        return False
    if (
        _decision_dimension(requirement) == "budget.payment_schedule"
        and not re.search(r"\b(project budget|total budget|budget amount)\b", text, re.I)
    ):
        return False
    has_budget_context = bool(
        re.search(r"\b(budget|project cost|total cost|project price)\b", text, re.I)
    )
    has_amount = bool(
        _CURRENCY_AMOUNT.search(text)
        or re.search(r"\b(?:budget|cost|price)\b.{0,30}\b\d[\d,.]*", text, re.I)
    )
    return has_budget_context and has_amount


def _has_concrete_deadline(requirement: Requirement) -> bool:
    text = _source_text(requirement)
    if _is_negated_or_unresolved(text):
        return False
    has_deadline_context = bool(
        re.search(
            r"\b(deadline|delivery date|due date|deliver by|due by|"
            r"finish by|complete by)\b",
            text,
            re.I,
        )
    )
    return has_deadline_context and bool(_DATE_PATTERN.search(text))


def _has_concrete_gateway(requirement: Requirement) -> bool:
    text = _source_text(requirement)
    if _is_negated_or_unresolved(text):
        return False
    return bool(
        re.search(
            r"\b(stripe|paypal|razorpay|adyen|authorize\.net|"
            r"square|braintree|worldpay|checkout\.com)\b",
            text,
            re.I,
        )
    )


def _has_dashboard_capabilities(requirement: Requirement) -> bool:
    text = _source_text(requirement)
    if _is_negated_or_unresolved(text):
        return False
    return bool(
        re.search(r"\b(dashboard|administrators?|admins)\b", text, re.I)
        and re.search(
            r"\b(manage|create|edit|delete|view|approve|review|publish|"
            r"update|moderate|export|configure)\b",
            text,
            re.I,
        )
    )


def _has_design_reference(requirement: Requirement) -> bool:
    text = _source_text(requirement)
    if _is_negated_or_unresolved(text):
        return False
    return bool(
        re.search(
            r"\b(reference|inspiration|example|style guide|brand guide)\b",
            text,
            re.I,
        )
    )


def _has_milestone_details(requirement: Requirement) -> bool:
    text = _source_text(requirement)
    if _is_negated_or_unresolved(text):
        return False
    milestone_positions = [
        match.span()
        for match in re.finditer(r"\b(milestones?|review dates?)\b", text, re.I)
    ]
    date_positions = [match.span() for match in _DATE_PATTERN.finditer(text)]
    return any(
        abs(milestone_start - date_end) <= 80
        or abs(date_start - milestone_end) <= 80
        for milestone_start, milestone_end in milestone_positions
        for date_start, date_end in date_positions
    )


def _has_payment_schedule_details(requirement: Requirement) -> bool:
    text = _source_text(requirement)
    if _is_negated_or_unresolved(text):
        return False
    has_schedule = bool(
        re.search(
            r"\b(payment schedule|installments?|payment milestones?)\b",
            text,
            re.I,
        )
    )
    has_details = bool(
        re.search(
            r"\b\d+(?:\.\d+)?\s*%|\b\d+\s+installments?\b|"
            r"\b(upfront|upon signing|on launch|on delivery|net\s+\d+|monthly|"
            r"weekly|quarterly|milestone)\b",
            text,
            re.I,
        )
    )
    return has_schedule and has_details


def _has_account_owner(requirement: Requirement) -> bool:
    text = _source_text(requirement)
    if _is_negated_or_unresolved(text):
        return False
    return bool(
        re.search(
            r"\b(client|customer|provider|agency|team|vendor)\s+(?:will\s+)?"
            r"(?:provid\w*|manag\w*|own\w*|maintain\w*)\b.{0,50}\b(account|hosting)\b",
            text,
            re.I,
        )
        or re.search(
            r"\b(account|hosting)\b.{0,40}\b(?:provided|managed|owned|maintained)"
            r"\s+by\s+(?:the\s+)?(client|customer|provider|agency|team|vendor)\b",
            text,
            re.I,
        )
        or re.search(
            r"\b(account|hosting)\s+owner(?:ship)?\s+(?:is|:)\s+"
            r"(?:the\s+)?(client|customer|provider|agency|team|vendor)\b",
            text,
            re.I,
        )
    )


def _has_concrete_platform(requirement: Requirement) -> bool:
    text = _source_text(requirement)
    if _is_negated_or_unresolved(text):
        return False
    return bool(
        re.search(
            r"\b(deploy|host|deployment target|hosting platform|use)\b",
            text,
            re.I,
        )
        and re.search(
            r"\b(aws|azure|gcp|google cloud|vercel|render|netlify|"
            r"client hosting|shared hosting)\b",
            text,
            re.I,
        )
    )


def _confirmed_resolves(
    unresolved: Requirement, confirmed: Requirement
) -> bool:
    dimension = _decision_dimension(unresolved)
    if confirmed.kind == "exclusion":
        return False

    if dimension == "budget.amount":
        return _has_concrete_budget(confirmed)
    if dimension == "timeline.deadline":
        return _has_concrete_deadline(confirmed)
    if dimension == "scope.page_count":
        return len(_page_counts(_source_text(confirmed))) == 1
    if dimension == "scope.page_names":
        counts = _page_counts(_source_text(unresolved))
        if not counts:
            counts = _page_counts(_source_text(confirmed))
        return _has_concrete_page_names(confirmed, counts[0] if counts else None)
    if dimension == "payment.gateway":
        return _has_concrete_gateway(confirmed)
    if dimension == "dashboard.capabilities":
        return _has_dashboard_capabilities(confirmed)
    if dimension == "design.references":
        return _has_design_reference(confirmed)
    if dimension == "timeline.milestones":
        return _has_milestone_details(confirmed)
    if dimension == "budget.payment_schedule":
        return _has_payment_schedule_details(confirmed)
    if dimension == "deployment.account_ownership":
        return _has_account_owner(confirmed)
    if dimension == "responsibility.content_images":
        if _is_negated_or_unresolved(_source_text(confirmed)):
            return False
        return bool(
            re.search(r"\b(images?|graphics|visual assets?)\b", _source_text(confirmed), re.I)
            and re.search(
                r"\b(suppl(?:y|ies|ied)|provid(?:e|es|ed)|responsib)\w*\b",
                _source_text(confirmed),
                re.I,
            )
        )
    if dimension == "responsibility.content_text":
        if _is_negated_or_unresolved(_source_text(confirmed)):
            return False
        return bool(
            re.search(r"\b(text|copy|written content)\b", _source_text(confirmed), re.I)
            and re.search(
                r"\b(suppl(?:y|ies|ied)|provid(?:e|es|ed)|responsib)\w*\b",
                _source_text(confirmed),
                re.I,
            )
        )
    if dimension == "responsibility.content":
        if _is_negated_or_unresolved(_source_text(confirmed)):
            return False
        return bool(
            re.search(r"\b(all content|content)\b", _source_text(confirmed), re.I)
            and re.search(
                r"\b(suppl(?:y|ies|ied)|provid(?:e|es|ed)|responsib)\w*\b",
                _source_text(confirmed),
                re.I,
            )
        )
    if dimension == "deployment.platform":
        return _has_concrete_platform(confirmed)
    if dimension == "design.palette":
        text = _source_text(confirmed)
        return not _is_negated_or_unresolved(text) and bool(
            re.search(
                r"\b(black|white|blue|red|green|yellow|orange|purple|pink|"
                r"brown|gray|grey|teal|navy|beige|gold|silver)\b|"
                r"#[0-9a-f]{3,8}\b",
                text,
                re.I,
            )
        )
    if dimension == "acceptance.criteria":
        return confirmed.category == "acceptance" and confirmed.kind in {
            "constraint",
            "context",
            "deliverable",
        } and not re.search(
            r"\b(define|confirm|specify|clarify|determine)\b",
            _source_text(confirmed),
            re.I,
        )
    return False


def _excluded_by_confirmed(
    requirement: Requirement, confirmed: Iterable[Requirement]
) -> bool:
    unresolved_text = _source_text(requirement)
    for item in confirmed:
        if item.kind != "exclusion":
            continue
        exclusion_text = _source_text(item)
        for pattern in _EXCLUDED_FEATURES.values():
            if pattern.search(exclusion_text) and pattern.search(unresolved_text):
                return True
    return False


def _already_confirmed(
    requirement: Requirement, confirmed: Iterable[Requirement]
) -> bool:
    confirmed_items = list(confirmed)
    # A broad feature-family exclusion cannot resolve opposing source instructions.
    if _is_conflict(requirement):
        return False
    if _excluded_by_confirmed(requirement, confirmed_items):
        return True
    return any(
        _confirmed_resolves(requirement, item)
        for item in confirmed_items
        if item.kind != "exclusion"
    )


def _format_count(count: str) -> str:
    return _DIGIT_WORDS.get(count, count)


def _project_noun(request_text: str) -> str:
    lowered = request_text.casefold()
    if re.search(r"\b(website|web site|webpage|web page)\b", lowered):
        return "website"
    if re.search(r"\b(app|application|mobile application)\b", lowered):
        return "application"
    return "project"


def _platform_name(confirmed: Iterable[Requirement]) -> str | None:
    for requirement in confirmed:
        match = re.search(
            r"\b(AWS|Azure|GCP|Google Cloud|Vercel|Render|Netlify)\b",
            _source_text(requirement),
            re.I,
        )
        if match:
            return match.group(1)
    return None


def _lowercase_subject_initial(subject: str) -> str:
    subject = re.sub(r"\s+", " ", subject).strip(" ,.;:!?")
    if not subject:
        return "the proposed feature"
    # Keep initialisms such as AI and API capitalized when used mid-sentence.
    if re.match(r"^[A-Z]{2,}(?:\b|-)", subject):
        return subject
    return subject[0].lower() + subject[1:]


def _unresolved_feature_question(requirement_text: str) -> str | None:
    text = requirement_text.strip().rstrip(" .?!")
    optional = re.fullmatch(
        r"(?P<subject>.+?)\s+(?:may|might|could)\s+be\s+"
        r"(?:added|introduced|included)\s+later\s+if\s+"
        r"(?P<condition>.+)",
        text,
        re.I,
    )
    if optional:
        subject = _lowercase_subject_initial(optional["subject"])
        condition = optional["condition"].strip().rstrip(" .?!")
        return f"Should we include {subject} if {condition}?"

    approval = re.fullmatch(
        r"(?P<subject>.+?)\s+(?:requires?|needs?)\s+"
        r"(?P<actor>management|the management|client|the client|"
        r"project owner|product owner|administrator|admin)\s+approval"
        r"(?:\s+(?:before|prior to)\s+(?P<when>[^.;!?]+))?",
        text,
        re.I,
    )
    if approval:
        subject = _lowercase_subject_initial(approval["subject"])
        actor = approval["actor"].casefold()
        actor = {
            "the management": "management",
            "the client": "the client",
            "administrator": "an administrator",
            "admin": "an administrator",
        }.get(actor, actor)
        when = approval["when"]
        timing = f" before {when.strip()}" if when else ""
        return f"Will {actor} approve {subject}{timing}?"

    return None


def _question_text(
    requirement: Requirement,
    confirmed: Iterable[Requirement],
    original_request: str,
) -> str:
    text = _source_text(requirement)
    lowered = text.casefold()
    dimension = _decision_dimension(requirement)

    if dimension.startswith("conflict:"):
        dates = list(dict.fromkeys(_DATE_PATTERN.findall(text)))
        if len(dates) >= 2:
            if re.search(r"\b(?:release|launch)\b", lowered):
                topic = "release date"
            elif re.search(r"\b(?:delivery|deadline)\b", lowered):
                topic = "delivery date"
            else:
                topic = "date"
            return f"Which {topic} should take precedence: {dates[0]} or {dates[1]}?"
        if "page" in lowered:
            counts = _page_counts(text)
            if len(counts) >= 2:
                return (
                    f"Should the {_project_noun(original_request)} contain {counts[0]} pages "
                    f"or {counts[1]} pages?"
                )
            return "Which page count is correct?"
        return (
            f"Which option should take precedence for "
            f"{requirement.text.rstrip(' .?')}?"
        )

    if requirement.category == "functionality":
        feature_question = _unresolved_feature_question(requirement.text)
        if feature_question:
            return feature_question

    if dimension == "scope.page_names":
        counts = _page_counts(text)
        if not counts:
            counts = [
                count
                for item in confirmed
                for count in _page_counts(_source_text(item))
            ]
        noun = _project_noun(original_request)
        if counts:
            return (
                f"Which {_format_count(counts[0])} pages should the "
                f"{noun} include?"
            )
        return "Which pages are required?"
    if dimension == "scope.page_count":
        return f"How many pages should the {_project_noun(original_request)} include?"
    if dimension == "payment.gateway":
        return "Which payment gateway should be used?"
    if dimension == "dashboard.capabilities":
        return "What should administrators be able to do in the admin dashboard?"
    if dimension == "design.references":
        return "What visual references or design examples should be followed?"
    if dimension == "timeline.milestones":
        return "What milestones or review dates are required?"
    if dimension.startswith("duration:"):
        return f"Could you specify the {requirement.text.strip().rstrip('.?')}?"
    if dimension == "timeline.deadline":
        return "What is the exact delivery deadline?"
    if dimension == "budget.payment_schedule":
        return "What payment schedule should be followed?"
    if dimension == "budget.amount":
        if "maintenance" in lowered and re.search(r"\b(?:post-launch|after launch|ongoing)\b", lowered):
            return "Should post-launch maintenance costs be covered by the stated project budget or funded separately?"
        return "What is the project budget?"
    if dimension == "deployment.account_ownership":
        platform = _platform_name(confirmed)
        account = f"the {platform} account" if platform else "the hosting account"
        return f"Who will provide and manage {account}?"
    if dimension == "responsibility.content_images":
        return "Who will supply the website images and graphics?"
    if dimension == "responsibility.content_text":
        return "Who is responsible for supplying website text?"
    if dimension == "responsibility.content":
        return "Who is responsible for supplying content?"
    if dimension == "deployment.platform":
        return "Where should the project be deployed?"
    if dimension == "design.palette":
        return "Which colors or color palette should the design use?"
    if dimension == "design.style":
        return "What visual style or reference should the website follow?"
    if dimension == "acceptance.criteria":
        return "What acceptance criteria will define completion?"

    subject = re.sub(
        r"^(?:confirm|define|specify|select|choose|resolve|provide|identify)\s+",
        "",
        requirement.text.strip(),
        flags=re.I,
    )
    subject = re.sub(r"^(?:the|a|an)\s+", "", subject, flags=re.I)
    subject = subject.rstrip(" .?!") or "this project"
    if subject.casefold() in {"functionality", "features", "details"}:
        subject = "the required capabilities"

    templates = {
        "objective": f"What is the primary objective for {subject}?",
        "scope": f"What should be included in the scope for {subject}?",
        "functionality": f"What functionality should {subject} support?",
        "design": f"What design choices should be used for {subject}?",
        "technical": f"Which technical approach should be used for {subject}?",
        "content": f"What content should be included for {subject}?",
        "responsibility": f"Who will be responsible for {subject}?",
        "timeline": "What is the exact delivery deadline?",
        "budget": "What is the project budget?",
        "constraint": f"What constraints must {subject} meet?",
        "acceptance": "What acceptance criteria will define completion?",
        "deployment": "Where should the project be deployed?",
        "other": f"Could you clarify {subject}?",
    }
    return templates[requirement.category]


def _question_group_key(requirement: Requirement, text: str) -> tuple[str, str]:
    return (_decision_dimension(requirement), _normalized(text))


def generate_clarification_questions(
    analysis: AnalysisResult,
) -> list[ClarificationQuestion]:
    groups = analysis.requirements
    confirmed = groups.confirmed
    unresolved = groups.unclear + groups.missing
    grouped: dict[tuple[str, str], tuple[str, str, list[str]]] = {}

    for requirement in unresolved:
        if _already_confirmed(requirement, confirmed):
            continue

        text = _question_text(requirement, confirmed, analysis.original_request)
        key = _question_group_key(requirement, text)
        priority = priority_for(requirement)
        if key in grouped:
            existing_text, existing_priority, references = grouped[key]
            if requirement.id not in references:
                references.append(requirement.id)
            if _PRIORITY_RANK[priority] < _PRIORITY_RANK[existing_priority]:
                grouped[key] = (existing_text, priority, references)
        else:
            grouped[key] = (text, priority, [requirement.id])

    questions = [
        ClarificationQuestion(
            id=f"Q-{index:03d}",
            text=text,
            priority=priority,
            requirement_ids=references,
        )
        for index, (text, priority, references) in enumerate(grouped.values(), start=1)
    ]
    ordered = prioritize_questions(questions)
    return [
        question.model_copy(update={"id": f"Q-{index:03d}"})
        for index, question in enumerate(ordered, start=1)
    ]
