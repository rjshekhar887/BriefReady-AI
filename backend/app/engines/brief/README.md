# Deterministic brief engine

`app.engines.brief.engine.generate_brief(analysis: AnalysisResult) -> BriefResult`
is a deterministic, offline transformation. It does not call an AI provider,
network service, database, or API route.

## Brief section mapping

Confirmed requirements are added in input order. Category mapping is:

| Requirement category | Brief section |
| --- | --- |
| objective | objective |
| scope | scope |
| functionality | features |
| design | design |
| technical | technical |
| content | content |
| responsibility | responsibilities |
| timeline | timeline |
| budget | budget |
| constraint | constraints |
| acceptance | acceptance |
| deployment | deployment |
| other | other |

Any confirmed requirement whose kind is `exclusion` is mapped to `exclusions`,
regardless of category. The generator retains requirement text verbatim and
associates each item with its supporting confirmed requirement IDs. Exact
duplicate text within a section produces one item with all supporting IDs.
Empty sections remain empty; formatters show them as "To be confirmed". The
title stays "Project Brief" because the frozen analysis contract has no explicit
project-title field.

## Deliverable eligibility and deduplication

Only confirmed requirements with kind `deliverable` enter the checklist.
Unclear, missing, excluded, constraint, decision, and context requirements
cannot become checklist entries. Texts differing only in whitespace or case
are treated as duplicates; punctuation, numbers, qualifiers, and wording are
otherwise retained. The first text is used and all eligible source IDs are
preserved. Checklist IDs are assigned in stable input order as `DEL-001`, etc.

## Clarification questions

Questions are generated only for unresolved requirements, using deterministic
templates for common categories and recognizable decisions (such as ASAP,
missing budget, page names versus page counts, payment gateway, dashboard
capabilities, milestones, payment schedules, account ownership, content
ownership, and acceptance criteria). Other cases use category-specific
templates.

Suppression compares a narrow decision dimension and requires a concrete
confirmed answer for that dimension. A page count does not resolve page names;
payment processing does not select a gateway; a deadline does not define
milestones; a budget does not define a payment schedule; and a deployment
platform does not establish account ownership. Confirmed data suppresses a
question only when it actually answers that decision. When equivalence is
uncertain, the question is retained. Explicit exclusions suppress questions
about the excluded feature. Contradictions remain questions even when another
requirement mentions the same topic.

Equivalent unresolved decisions are deduplicated by both decision dimension
and normalized question text, preserving all distinct unresolved source IDs.
Distinct decisions are not merged merely because they share a category or
keywords.

## Priority rubric

Priority is a decision-support ordering, not a probability or confidence score.

* **High:** contradictory statements; scope/objective; core functionality;
  deadlines, budget, acceptance; deployment/account ownership; or blocking
  technical choices.
* **Medium:** design/content, ordinary implementation details, constraints,
  nonessential ownership decisions, and other material clarifications.
* **Low:** explicit optional, minor, nonessential, or nice-to-have preferences,
  unless the question also represents a contradiction.

Questions are returned high → medium → low with stable original order within
each level. This deliberately follows the assignment's ordering rule. The
shared `brief-result.json` fixture lists questions in unresolved-input order
instead, so its question array order is not used as the prioritization
expectation; its templates, priorities, traceability, and data shape remain
reference examples.

## Traceability and formatters

The public engine validates the input with shared contract validators and
validates its completed `BriefResult` against the same `AnalysisResult`.
Brief items and deliverables reference confirmed IDs only; questions reference
unclear/missing IDs only. Generated checklist/question IDs are stable and
unique. Structural validation cannot prove semantic entailment; source
requirement quality remains the requirement analyzer's responsibility.

`format_brief_markdown` and `format_brief_plain_text` render all canonical
sections, grouping content/responsibilities and constraints/exclusions for
readability. `format_deliverables` and `format_questions` produce copy-ready
lists. These utilities do not change the structured result.

Readiness scoring, answer-loop state, persistence, collaboration, and richer
export workflows are not implemented; they are future features, not part of
this deterministic Round 2 engine.
