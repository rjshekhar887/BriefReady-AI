# BriefReady AI
CodeUnited India 2026 — Round 2. Evidence-grounded project requirement analysis and brief generation.

**Phase zero — shared foundation only; not a releasable application.** The analysis and readiness endpoints return explicit 503 errors until real engines are integrated; no silent mock succeeds. `main` remains the stable release branch.

## Run locally

Python 3.11+:
```sh
python -m venv .venv
# macOS/Linux: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements-dev.txt
cd backend
python -m pytest
python -m uvicorn app.main:app --port 8000
```

Liveness: http://localhost:8000/health. API docs: http://localhost:8000/docs.
Copy root .env.example to .env, set your OpenAI-compatible provider URL, key and model; the backend loads it automatically. Never commit that file. No real provider is required to run foundation tests.

Read [AGENTS.md](AGENTS.md) for ownership and [contract v1.0.0](contracts/README.md) for schemas, fixtures, endpoints and interfaces. Member branches must start from the verified develop foundation. The MIT license is unchanged.
