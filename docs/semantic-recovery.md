# Semantic recovery verification

Work remains on `fix/generalized-semantic-recovery`, PR #34. Do not merge or deploy before live acceptance.

## Confirmed findings

- The validator interpreted operational prohibitions as scope exclusions. The extraction and repair prompts explicitly reinforced this error.
- Imperative runtime rules required a modal word such as `must`, rejecting commands such as `refresh availability`.
- The hotel timeline shared `initial release` with an unrelated exclusion list. The validator interpreted the exclusion's scope boundary as negation of the milestone and demanded unrelated evidence in the scheduling conflict quote.
- One semantic repair was allowed even when the next failure was different and the total call budget had room. Recovery now allows another repair for a changed item-failure set, while repeated failures stop and the three-call limit and deadline remain enforced.

The original production provider response is unavailable. Synthetic reproductions demonstrate these defects, not the exact sequence of original generated labels.

## Representation and integrity

The existing contiguous evidence field can represent distant statements by quoting their complete intervening span. No schema, signing or API contract change is needed. Never splice excerpts. Existing final validation, accepted-item preservation, missing-patch rejection and source checks remain enabled.

Explicit management/stakeholder/client approval dependencies are checked across source clauses, including paragraph boundaries. This is conservative lexical handling, not comprehensive discourse resolution. Pronoun-only references and novel grammatical constructions remain limitations. Source-wide material completeness is not guaranteed: the hotel regression checks all supplied material clauses, but does not constitute a general omission detector for arbitrary provider outputs.

## Deterministic commands

From `backend`: `../.venv/bin/python -m pytest -q`, `../.venv/bin/python -m compileall -q app`, `../.venv/bin/python -m pip check`.

From `frontend`: `npm test`, `npm run typecheck`, `VITE_API_BASE_URL=http://127.0.0.1:8112 npm run build`.

From repository root: `.venv/bin/python e2e/journey.py`. Install Playwright in the virtualenv if absent. The runner uses installed Chromium, a fixture provider on 8113, backend on 8112 and frontend on 4174. The frontend must be built with the above API URL. Never point the fixture runner at production.

Permanent fixtures: `backend/tests/requirements/fixtures/hotel-production.txt` and `hotel-provider.json`. Provider JSON is deliberately constructed test data, not a captured Gemini response. Recovery tests exercise a changed second failure and repeated-failure termination.

## Outstanding live matrix

Use existing Gemini settings through secure environment bindings. Run the exact hotel request five times on staging, then test the recovered historical near-limit request (if available), a new near-limit runtime-restriction request, college, healthcare, warehouse, e-commerce, LMS, financial management, logistics, unseen stakeholder conflicts, mixed negative conditions, nested dependencies and distant opposing statements.

Record every attempt: input identifier and length, status, latency, calls, repairs, exact evidence, classification, material coverage, exclusions, conflicts, unsupported claims, clarification quality and readiness consistency. A 200 response alone does not pass. Inspect every material obligation and qualifier against the source; stop on genuine semantic failures. Do not substitute fixture results for this matrix.

After live acceptance, follow reviewed integration/release PRs and verify identical Render/Vercel revisions. Production acceptance requires three independent exact-hotel successes plus college, healthcare, warehouse, near-limit, unseen mixed conditions and unseen stakeholder conflicts. Verify tracing, clarification, regeneration, readiness, deliverable preservation, clipboard and desktop/mobile workflows. No live-provider or production acceptance has been performed for this branch.
