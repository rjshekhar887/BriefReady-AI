from app.engines.brief.engine import generate_brief
from app.schemas.models import AnalysisResult


def build_analysis(confirmed=(), unclear=(), missing=()):
    source_requirements = list(confirmed) + list(unclear)
    original_request = " ".join(item[2] for item in source_requirements)
    if not original_request:
        original_request = "The client requests a project."

    def make_items(items, start, has_evidence):
        result = []
        for offset, (category, kind, text) in enumerate(items):
            result.append(
                {
                    "id": f"REQ-{start + offset:03d}",
                    "category": category,
                    "kind": kind,
                    "text": text,
                    "evidence": text if has_evidence else None,
                    "reason": (
                        "Explicitly stated in the request."
                        if has_evidence
                        else "The request does not specify this decision."
                    ),
                }
            )
        return result

    return AnalysisResult(
        original_request=original_request,
        requirements={
            "confirmed": make_items(confirmed, 1, True),
            "unclear": make_items(unclear, len(confirmed) + 1, True),
            "missing": make_items(
                missing, len(confirmed) + len(unclear) + 1, False
            ),
        },
    )


def questions(analysis):
    return generate_brief(analysis).questions


def test_five_page_count_does_not_suppress_missing_page_names():
    result = generate_brief(
        build_analysis(
            confirmed=[
                ("scope", "deliverable", "Build a 5-page website"),
            ],
            missing=[
                ("scope", "decision", "Confirm which pages are required"),
            ],
        )
    )

    assert len(result.questions) == 1
    assert result.questions[0].text == "Which five pages should the website include?"
    assert result.questions[0].requirement_ids == ["REQ-002"]


def test_page_names_suppress_only_when_all_confirmed_pages_resolve_the_list():
    complete_list = build_analysis(
        confirmed=[
            (
                "scope",
                "deliverable",
                "Build a 5-page website with Home, About, Services, Pricing, and Contact pages",
            ),
        ],
        missing=[
            ("scope", "decision", "Confirm which pages are required"),
        ],
    )
    partial_list = build_analysis(
        confirmed=[
            (
                "scope",
                "deliverable",
                "Build a 5-page website with Home and Contact pages",
            ),
        ],
        missing=[
            ("scope", "decision", "Confirm which pages are required"),
        ],
    )

    assert not questions(complete_list)
    assert len(questions(partial_list)) == 1


def test_payment_feature_does_not_suppress_missing_gateway():
    result = questions(
        build_analysis(
            confirmed=[
                (
                    "functionality",
                    "deliverable",
                    "Build an e-commerce website with payment processing",
                ),
            ],
            missing=[
                ("technical", "decision", "Select the payment gateway"),
            ],
        )
    )

    assert [item.text for item in result] == ["Which payment gateway should be used?"]
    assert result[0].requirement_ids == ["REQ-002"]


def test_dashboard_deliverable_does_not_resolve_dashboard_capabilities():
    result = questions(
        build_analysis(
            confirmed=[
                ("functionality", "deliverable", "Include an admin dashboard"),
            ],
            missing=[
                ("functionality", "decision", "What functionality must administrators have?"),
            ],
        )
    )

    assert [item.text for item in result] == [
        "What should administrators be able to do in the admin dashboard?"
    ]


def test_confirmed_colors_do_not_suppress_missing_design_references():
    result = questions(
        build_analysis(
            confirmed=[
                ("design", "constraint", "Use a blue and white color scheme"),
            ],
            missing=[
                ("design", "decision", "Which visual references or design examples should be followed?"),
            ],
        )
    )

    assert [item.text for item in result] == [
        "What visual references or design examples should be followed?"
    ]


def test_confirmed_deadline_does_not_suppress_missing_milestones():
    result = questions(
        build_analysis(
            confirmed=[
                ("timeline", "constraint", "Deliver by 31 January 2027"),
            ],
            missing=[
                ("timeline", "decision", "What milestones or review dates are required?"),
            ],
        )
    )

    assert [item.text for item in result] == [
        "What milestones or review dates are required?"
    ]


def test_confirmed_budget_does_not_suppress_missing_payment_schedule():
    result = questions(
        build_analysis(
            confirmed=[
                ("budget", "constraint", "The project budget is INR 50000"),
            ],
            missing=[
                ("budget", "decision", "What is the payment schedule?"),
            ],
        )
    )

    assert [item.text for item in result] == [
        "What payment schedule should be followed?"
    ]


def test_confirmed_hosting_platform_does_not_suppress_account_ownership():
    result = questions(
        build_analysis(
            confirmed=[
                ("deployment", "deliverable", "Deploy the application to AWS"),
            ],
            missing=[
                ("responsibility", "decision", "Who will provide and manage the AWS account?"),
            ],
        )
    )

    assert [item.text for item in result] == [
        "Who will provide and manage the AWS account?"
    ]
    assert result[0].priority == "high"


def test_text_responsibility_does_not_suppress_image_responsibility():
    result = questions(
        build_analysis(
            confirmed=[
                ("responsibility", "constraint", "Client provides website text"),
            ],
            missing=[
                ("responsibility", "decision", "Who supplies images and graphics?"),
            ],
        )
    )

    assert [item.text for item in result] == [
        "Who will supply the website images and graphics?"
    ]


def test_exact_confirmed_budget_suppresses_duplicate_budget_question():
    result = questions(
        build_analysis(
            confirmed=[
                ("budget", "constraint", "The project budget is INR 50000"),
            ],
            missing=[
                ("budget", "decision", "What is the project budget?"),
            ],
        )
    )

    assert not result


def test_exact_confirmed_deadline_suppresses_duplicate_deadline_question():
    result = questions(
        build_analysis(
            confirmed=[
                ("timeline", "constraint", "Deliver by 31 January 2027"),
            ],
            missing=[
                ("timeline", "decision", "Confirm the exact delivery deadline"),
            ],
        )
    )

    assert not result


def test_distinct_missing_decisions_in_same_category_are_not_merged():
    result = questions(
        build_analysis(
            missing=[
                ("scope", "decision", "Confirm which pages are required"),
                ("scope", "decision", "Confirm which product categories are required"),
            ]
        )
    )

    assert len(result) == 2
    assert len({item.text for item in result}) == 2
    assert [item.requirement_ids for item in result] == [["REQ-001"], ["REQ-002"]]


def test_distinct_questions_sharing_budget_keywords_are_not_merged():
    result = questions(
        build_analysis(
            missing=[
                ("budget", "decision", "Confirm the project budget"),
                ("budget", "decision", "Confirm the payment schedule"),
            ]
        )
    )

    assert [item.text for item in result] == [
        "What is the project budget?",
        "What payment schedule should be followed?",
    ]
    assert [item.requirement_ids for item in result] == [["REQ-001"], ["REQ-002"]]


def test_conflicting_page_counts_create_high_priority_question():
    result = questions(
        build_analysis(
            unclear=[
                (
                    "scope",
                    "decision",
                    "The client requests both five pages and eight pages for the website",
                ),
            ]
        )
    )

    assert len(result) == 1
    assert result[0].text == "Should the website contain 5 pages or 8 pages?"
    assert result[0].priority == "high"
    assert result[0].requirement_ids == ["REQ-001"]


def test_explicit_login_exclusion_suppresses_login_work_and_checklist_item():
    result = generate_brief(
        build_analysis(
            confirmed=[
                ("scope", "deliverable", "Build a portfolio website"),
                ("constraint", "exclusion", "Do not include login"),
            ],
            missing=[
                ("functionality", "decision", "Define login functionality"),
            ],
        )
    )

    assert [item.text for item in result.deliverables] == [
        "Build a portfolio website"
    ]
    assert result.brief.sections[8].items[0].text == "Do not include login"
    assert not result.questions


def test_same_broad_topic_does_not_suppress_unclear_decision():
    result = questions(
        build_analysis(
            confirmed=[
                ("scope", "deliverable", "Build a 5-page website"),
            ],
            unclear=[
                ("scope", "decision", "Confirm which pages are required"),
            ],
        )
    )

    assert len(result) == 1
    assert result[0].requirement_ids == ["REQ-002"]


def test_duplicate_unresolved_decisions_combine_only_their_own_ids():
    result = questions(
        build_analysis(
            missing=[
                ("budget", "decision", "Confirm the project budget"),
                ("budget", "decision", "What is the project budget?"),
            ]
        )
    )

    assert len(result) == 1
    assert result[0].requirement_ids == ["REQ-001", "REQ-002"]


def test_question_references_contain_only_unresolved_requirement_ids():
    result = questions(
        build_analysis(
            confirmed=[
                ("scope", "deliverable", "Build a 5-page website"),
            ],
            missing=[
                ("scope", "decision", "Confirm which pages are required"),
            ],
        )
    )

    assert result[0].requirement_ids == ["REQ-002"]
    assert all("REQ-001" not in item.requirement_ids for item in result)


def test_question_order_is_priority_sorted_and_deterministic():
    source = build_analysis(
        missing=[
            ("design", "decision", "Confirm optional visual references"),
            ("budget", "decision", "Confirm the project budget"),
            ("timeline", "decision", "Confirm the exact delivery deadline"),
        ]
    )
    first = questions(source)
    second = questions(source)

    assert [item.priority for item in first] == ["high", "high", "low"]
    assert [item.id for item in first] == ["Q-001", "Q-002", "Q-003"]
    assert [item.model_dump() for item in first] == [
        item.model_dump() for item in second
    ]


def test_generation_does_not_mutate_analysis():
    source = build_analysis(
        confirmed=[
            ("scope", "deliverable", "Build a 5-page website"),
        ],
        missing=[
            ("scope", "decision", "Confirm which pages are required"),
            ("budget", "decision", "Confirm the project budget"),
        ],
    )
    before = source.model_dump(mode="json")

    generate_brief(source)

    assert source.model_dump(mode="json") == before


def test_fully_specified_request_has_no_unnecessary_questions():
    source = build_analysis(
        confirmed=[
            ("scope", "deliverable", "Build a 5-page website"),
            (
                "scope",
                "context",
                "The pages are Home, About, Services, Pricing, and Contact",
            ),
            ("budget", "constraint", "The project budget is INR 50000"),
            ("timeline", "constraint", "Deliver by 31 January 2027"),
        ]
    )

    assert not questions(source)


def test_concrete_gateway_choice_suppresses_duplicate_gateway_question():
    result = questions(
        build_analysis(
            confirmed=[
                ("technical", "constraint", "Use Stripe for payment processing"),
            ],
            missing=[
                ("technical", "decision", "Select the payment gateway"),
            ],
        )
    )

    assert not result


def test_confirmed_dashboard_actions_resolve_dashboard_capabilities():
    result = questions(
        build_analysis(
            confirmed=[
                (
                    "functionality",
                    "deliverable",
                    "The admin dashboard lets staff manage products and orders",
                ),
            ],
            missing=[
                (
                    "functionality",
                    "decision",
                    "What functionality must administrators have?",
                ),
            ],
        )
    )

    assert not result


def test_confirmed_account_owner_resolves_account_ownership_question():
    result = questions(
        build_analysis(
            confirmed=[
                (
                    "responsibility",
                    "constraint",
                    "The client will provide and manage the AWS account",
                ),
            ],
            missing=[
                (
                    "responsibility",
                    "decision",
                    "Who will provide and manage the AWS account?",
                ),
            ],
        )
    )

    assert not result


def test_confirmed_page_count_resolves_count_even_when_page_names_are_also_listed():
    result = questions(
        build_analysis(
            confirmed=[
                (
                    "scope",
                    "deliverable",
                    "Build a 5-page website with Home, About, Services, Pricing, and Contact pages",
                ),
            ],
            missing=[
                ("scope", "decision", "How many pages should the website include?"),
            ],
        )
    )

    assert not result


def test_payment_schedule_amount_does_not_resolve_total_project_budget():
    result = questions(
        build_analysis(
            confirmed=[
                (
                    "budget",
                    "constraint",
                    "Pay INR 50000 in two installments",
                ),
            ],
            missing=[
                ("budget", "decision", "Confirm the total project budget"),
            ],
        )
    )

    assert [item.text for item in result] == ["What is the project budget?"]


def test_confirmed_milestone_dates_resolve_duplicate_milestone_question():
    result = questions(
        build_analysis(
            confirmed=[
                (
                    "timeline",
                    "constraint",
                    "Milestones: design review on 10 January 2027 and launch on 31 January 2027",
                ),
            ],
            missing=[
                ("timeline", "decision", "What milestones or review dates are required?"),
            ],
        )
    )

    assert not result


def test_negated_or_unresolved_confirmed_text_never_suppresses_a_question():
    cases = [
        (
            ("budget", "constraint", "The project budget is INR 50000 but remains TBD"),
            ("budget", "decision", "Confirm the project budget"),
            "What is the project budget?",
        ),
        (
            ("technical", "constraint", "Do not use Stripe for payment processing"),
            ("technical", "decision", "Select the payment gateway"),
            "Which payment gateway should be used?",
        ),
        (
            ("deployment", "constraint", "Do not deploy the application to AWS"),
            ("deployment", "decision", "Where should the project be deployed?"),
            "Where should the project be deployed?",
        ),
        (
            (
                "timeline",
                "constraint",
                "No milestones are defined; deliver by 31 January 2027",
            ),
            ("timeline", "decision", "What milestones or review dates are required?"),
            "What milestones or review dates are required?",
        ),
    ]

    for confirmed, missing, expected_question in cases:
        result = questions(
            build_analysis(confirmed=[confirmed], missing=[missing])
        )
        assert expected_question in [item.text for item in result]
