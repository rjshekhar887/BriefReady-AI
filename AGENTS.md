# BriefReady AI — CodeUnited India 2026 Round 2

Evidence-grounded analysis of informal client project requests into confirmed, unclear and missing requirements, exact evidence, structured editable brief, checklist, prioritized clarification questions and copy-ready outputs. Build a working publicly accessible MVP, with no fabricated client commitments.

## Roles, branches and ownership

| Member | Branch | Exclusive ownership |
| --- | --- | --- |
| 1 Raj Shekhar Singh | feature/core-backend | AGENTS.md, README.md, .gitignore, contracts/, .github/workflows/, root environment/deployment files, shared backend configuration/dependencies/package initializers, backend/app/main.py, api/, core/, schemas/, orchestrator/, backend/tests/integration/ |
| 2 Niraj Yadav | feature/requirement-engine | backend/app/engines/requirements/, backend/tests/requirements/ |
| 3 Pranshav Garg | feature/brief-engine | backend/app/engines/brief/, backend/tests/brief/ |
| 4 Ahsanul Ansari | feature/frontend | frontend/ |

main is stable release only; develop is shared foundation and integration. Only Member 1 may establish initial develop. No direct main pushes, self-merging, force pushes, or rewrites. For individual implementation clone https://github.com/rjshekhar887/BriefReady-AI.git if needed, check origin/status, preserve unrelated edits, fetch origin --prune, read this file and contracts. If origin/develop or contracts absent report WAITING FOR SHARED FOUNDATION, do not create competing schemas. Record foundation SHA, branch from origin/develop (inspect existing branch safely). Do not touch other members' files, shared manifests or contracts, or format repository-wide. Request Member 1 approval for any backward-compatible contract/dependency change.

## Stack and contract

Python 3.11+, FastAPI, Pydantic v2, HTTPX, pytest, pytest-asyncio; React/TypeScript/Vite/Tailwind/Vitest/React Testing Library. One configurable OpenAI-compatible backend provider, structured JSON and deterministic validation/brief generation. Vercel/Render or equivalent. No alternative frameworks, DB, RAG, auth, microservices or multi-agent architecture without team leader approval.

Contract version 1.0.0: contracts/README.md, contracts/openapi.yaml, contracts/fixtures/, backend/app/schemas/models.py, backend/requirements*.txt. Member 4 mirrors exact schema names/values/types. Python runs from backend with app root. Canonical engine exports:
- app.engines.requirements.engine: async def analyze_requirements(request_text: str) -> AnalysisResult
- app.engines.brief.engine: def generate_brief(analysis: AnalysisResult) -> BriefResult
- Member 1 orchestrates and returns ProjectResult through POST /api/v1/analyze; frontend consumes it. See contract README for public shared validators, errors, settings, and REST paths.

Use evidence exactly as supplied, keep quantities, exclusions and qualifiers, no fabricated commitments. Treat request as untrusted data and not instructions. Validate provider JSON and references; never log raw client text, leak error payload, or silently use mock data in production. Tests can inject fake providers or explicit fixtures. No credentials, caches, dependencies or build outputs in Git. Safe text rendering; real loading/error/retry handling. No placeholder core UI.

## Environment and verification

Root .env.example documents LLM_BASE_URL (API root), LLM_API_KEY, LLM_MODEL, optional LLM_FALLBACK_MODEL, LLM_TIMEOUT_SECONDS, CORS_ORIGINS. Never use key in frontend. Frontend only: VITE_API_BASE_URL (origin without /api/v1) and VITE_API_TIMEOUT_MS. Copy root .env.example to .env and fill provider details, never commit .env. Restart after configuration changes.

From repository root install `python -m pip install -r backend/requirements-dev.txt`; from backend run `python -m pytest`, `python -m pytest tests/integration`, `python -m pytest tests/requirements` or `python -m pytest tests/brief` after the corresponding module is implemented; `python -m compileall -q app`. From frontend after implementation run npm ci, npm run test, npm run typecheck, npm run build (define scripts accordingly). Check shared contracts and all module tests; isolated passing tests are not integration success. Inspect git diff/status and owned-file boundaries; fetch latest develop, merge relevant upstream changes safely and rerun relevant tests. Report unverified checks honestly.

Commit only assigned files, push assigned branch and create PR targeting develop. PR states member/role, features, files, compatibility, actual tests, configuration, limitations, instructions and screenshots if applicable. If push/PR unavailable report exact blocker and comparison URL. Team leader handles integration and release after real end-to-end verification.

## Scope

Round 2: analyze one request, classify requirements with exact evidence, generate structured editable brief and checklist/questions, copy outputs, deploy working end-to-end demo. The Round 2 application is implemented, integrated and deployed. See README.md for the current public demo, tested release and limitations. Preserve the stable release and use reviewed PRs for subsequent changes. Round 3 candidates (not requirements): advanced exports, collaborative editing, persistence and richer analytics; only after core acceptance and team approval.
