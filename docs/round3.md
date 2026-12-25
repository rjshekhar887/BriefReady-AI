# Round 3 implementation and release report

[Judge walkthrough](judges.md) · [Initial plan](round3-plan.md) · [Repository setup](../README.md)

## Engineering record

Round 2 main 628e645 and develop c0f2931 had identical trees. The feature branch starts from develop. The existing production API successfully analyzed the exact 571-character walkthrough, classified QR as unclear and returned a missing hosting decision. The earlier question generator interpreted “provider” in the explanation as account ownership and produced an awkward QR prompt. The Markdown export omitted classification and source evidence. Individual questions had no answer model. No tracing or risk score existed.

| Official commitment | Delivered behavior and acceptance evidence | Implementation |
| --- | --- | --- |
| Interactive Evidence Tracing | Select a requirement, move between passages and return from the highlight. Repeated or missing evidence gets no invented position. Verified Unicode, overlap, blank lines and desktop/mobile navigation. | backend/app/review/evidence.py, frontend/src/components/requirement-analysis/, test_tracing.py |
| Client Clarification and Brief Regeneration | Replays answers against a signed extraction, reuses the 14-section and checklist renderers, retains IDs and reopens cleared decisions. Browser checks verify two rounds, updated checklist, original text and clipboard. Vitest covers failure recovery and draft protection. | backend/app/review/{clarifications,regenerate}.py, backend/app/api/reviews.py, frontend/src/hooks/useRegeneration.ts, AnswersPanel.tsx, App.tsx, services/api.ts, utils/formatters.ts |
| Project Readiness and Scope Risk Assessment | Per-question risk explanations, priority weights, blockers, conflict links, recommendations and before/after summaries. Tests cover grouped decisions, conflicting page counts, optional items, exclusions and empty scope. | backend/app/review/readiness.py, frontend/src/components/Readiness.tsx, test_reviews.py, review.test.tsx, e2e/journey.py |

## Data flow and contracts

The application mounts a FastAPI review sub-application. Inspect its [interactive docs](http://127.0.0.1:8000/api/v2/docs) or GET /api/v2/openapi.json for the complete types. The old /api/v1/analyze and /openapi.json remain unchanged. Both versions use the same provider, deadline, fallback, validation, rate limiter, concurrency limit, CORS and body guard. The v2 application uses the existing error envelope. A 422 during regeneration can mean invalid answers or an expired or modified extraction.

- POST /api/v2/analyze accepts the v1 AnalyzeRequest. It runs the existing pipeline, then builds a Review. Its base is the immutable AnalysisResult with original_request and the original three requirement groups. The server signs the serialized base with HMAC-SHA256. The signature protects integrity, provides no confidentiality and is never included in copied reviews.
- POST /api/v2/regenerate accepts the original base and signature plus the complete replacement array of answers. Each entry contains question_id and answer. Use at most 50 distinct generated IDs, 1,000 Unicode code points per nonblank answer and 10,000 in total. The configured raw byte limit applies to the entire body, including base. Omission reopens a decision. Repeating the same input is idempotent. Zero provider calls.
- Both responses include base, signature, effective requirements, brief, deliverables, open questions, decisions, traces and assessment. The React adapter derives original_request from base. A decision retains the original question ID, text, priority and requirement_ids plus answer, source, status, explanation and conflict_ids. States are unanswered, unresolved, conflict and resolved. References stay tied to the initial question set even after earlier decisions close.
- Evidence remains the original quote or null, even for a newly resolved missing item. The answer lives on its decision. Trace offsets count Unicode code points from zero, excluding the end. The client slices Array.from(text) and checks the entire quote. One unique verbatim match can span multiple sentences or lines. Longer quoted context can distinguish repeated words. Indistinguishable matches report ambiguity and a count. Shared and overlapping excerpts are rendered one selected requirement at a time.
- The client retains the last valid review and local drafts until the replacement is validated. New analysis and regeneration are mutually exclusive. Aborted or stale responses are discarded. Manual text edits and progress require confirmation before replacement. Copy uses saved answers and current editable drafts. Reloading clears session state.

## Decision rules and limitations

The original extraction is model-assisted. Only explicit, supported English answer forms can close decisions. The rules check relevance, uncertainty, opposing instructions and reversals against commitments and other accepted answers. They recognize direct inclusion or exclusion, page counts, common page lists, concrete currency amounts and dates, named deployment platforms, hosting and content ownership, and selected gateway, dashboard, design and acceptance answers. A grouped question can update several linked requirements. Keep distinct questions in separate fields.

For example, “QR attendance is required for launch” confirms an identified QR attendance feature. “No, don’t include QR attendance” excludes it. “Include QR attendance in phase two” leaves launch scope open. “Use AWS” identifies a platform without assigning its owner. Currency codes, thousands separators and explicit calendar dates are compared by value. The client checks each reported risk and score against the response, including ties rounded to even.

Unsupported wording, new conditions and compound changes stay open for review. The engine does not create new work from incidental details or silently amend previously confirmed scope. Reanalyze a revised source for a negotiated change. These rules cannot establish semantic truth, detect every contradiction or recover facts omitted by extraction. Review the original and answers with the client. Multiple noncontiguous independent quotes are limited by the original one-quote-per-requirement extractor. Use separate extracted items for separate quotes.

## Readiness rubric

Start with the existing question engine, which filters already settled or excluded topics and groups matching decisions. Each remaining question contributes once, regardless of the number of referenced requirements. Empty brief sections alone cost nothing. The score is the nearest integer to 2,500 / (25 + sum of weights). This is a normalized inverse scale. A total of 25 halves the initial 100, avoiding a hard zero cutoff on longer projects. Rounding can hide small changes. Weights express review priority, with a blocker outweighing two high priorities. They are design choices, not measured probabilities.

| Severity | Weight | Trigger |
| --- | ---: | --- |
| Critical | 16 | Contradiction, conflicting answer, explicit blocking language, or no confirmed deliverable and no open scope question |
| High | 6 | High priority, including scope, budget, deadlines and deployment |
| Moderate | 3 | Medium priority, including ordinary design or content choices |
| Minor | 1 | Low priority, including explicitly optional details |

Critical issues remain visible regardless of the total. The no-deliverable fallback links to the intake when there is no question. An empty extraction is unscored. Editing a draft never changes readiness. The formula is recalculated from accepted decisions on each regeneration.

## Verification and release

The first local candidate passed 269 pytest cases (one optional live-provider skip), 38 Vitest tests, Python compilation and dependency checks, TypeScript and Vite production build. Chromium passed the two college runs at 1366 and 390 pixels plus six additional scenarios. The production v1 health, readiness, CORS response, schema and synthetic college POST were verified. No local provider key was available. Vercel built a protected preview. Production Render briefly returned 502, recovered to healthy and ready, and returned 404 for the v2 schema. The production origin passed preflight and the branch preview origin was rejected. Use an authorized staging service with its exact preview origin allowed. The candidate has not been released to production. CI status belongs to the feature PR.

Baseline passed 234 pytest cases plus one opt-in skip and 33 Vitest tests. See the [workflow](../.github/workflows/checks.yml) for the CI commands. App.test.tsx now wraps the original sample in the v2 response shape while preserving its assertions and the separate v1 client tests. No backend or frontend runtime dependency was added.

Run the browser check from the repository root in an activated backend virtual environment with frontend dependencies installed. Browser tooling is test-only.

~~~sh
python -m pip install playwright==1.62.0
python -m playwright install chromium
VITE_API_BASE_URL=http://127.0.0.1:8112 npm run build --prefix frontend
python e2e/journey.py
~~~

CI uses the hosted runner's Chrome. Locally the script uses system Chromium or the Playwright installation. The script starts a loopback fixture provider, real API and static build on ports 8113, 8112 and 4174. It uses a saved synthetic extraction from the public API and exercises the actual provider adapter, normalization, evidence validators, generation, React UI and clipboard. The production app never loads those fixtures. Rebuild for the desired deployment origin after testing.

1. Review the feature PR into develop. Require successful integration checks. Test a configured staging provider, including the college walkthrough, before the separate reviewed release PR from develop to main. Record current Render and Vercel deployment IDs and settings.
2. After approval, deploy that reviewed SHA on Render first. The blueprint disables automatic deployment. Configure existing LLM variables and exact CORS origins. Keep REVIEW_SIGNING_KEY private, stable and shared across workers. Use at least 32 random bytes. The blueprint generates a value for new services. A blank key uses a single-process random key and restarts invalidate in-flight reviews. Rotation requires fresh analysis.
3. Confirm /health, /ready, both schemas and browser preflight for both v2 POST paths. Test an actual analysis and answer before deploying the Vercel frontend. Confirm its production branch and build settings in Vercel. The branch mapping is not checked into this repository. Never deploy the E2E build.
4. Repeat the walkthrough at the production origin after Vercel promotion. Save the SHA, smoke-test outcome and restrictions. Cold starts and provider outages can cause temporary failures. Retry only after readiness returns.
5. For rollback, restore the recorded Vercel deployment first, then the earlier Render revision and its settings. V1 remains available during the transition. Verify an actual v1 analysis.

Codex assisted the Round 3 implementation, tests and documentation. No new adoption, impact or independently verified prior AI tool usage is claimed.
