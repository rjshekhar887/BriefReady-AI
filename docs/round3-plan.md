# Round 3 implementation plan

Integration starts at develop c0f2931, identical in content to main 628e645. PRs 1–10 integrated the engines, client and reliability fixes. No existing Round 3 branch or answer processing was found. The v1 client and server reject extra fields and require original evidence for every confirmation. The public college request succeeded but produced an awkward feature question. Questions are renumbered on generation, the UI displays quotes without positions, and complete copy omits evidence.

Baseline on Python 3.12 and Node 24 passed 234 backend tests (one opt-in provider skip), 33 frontend tests, compileall, pip check, typecheck and build. No configured lint/format script. Local health worked and missing provider credentials correctly returned 503. Production health, readiness, v1 schema and analysis passed.

1. **Interactive Evidence Tracing**. Derive exact, zero-based, half-open Unicode code point spans from validated evidence. Check ambiguity, multiple passages, shared and overlapping quotes, bounds, desktop and mobile navigation.
2. **Client Clarification and Brief Regeneration**. Mount a separately documented v2 API with signed immutable extraction, stable initial decisions and bounded replacement answers. Reuse the brief engine. Require concrete relevant answers, preserve exclusions, reject tampering and keep open decisions visible. Test failures, reversible edits, multiple rounds, manual draft protection and copy.
3. **Project Readiness and Scope Risk Assessment**. Score unique actionable questions deterministically using existing priorities plus blockers. Show deductions, reasons and links. Verify exclusions, conflicts, monotonic improvement and empty extractions.

Integrate and inspect the college journey with a controlled provider in Chromium. Run all checks, compare frozen v1, review the diff, publish a feature PR to develop and check CI. Production promotion requires team review. Keep v1 available for rollback. Never expose provider keys or send answer text to the model.
