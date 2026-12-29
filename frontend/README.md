# BriefReady AI Frontend

React and TypeScript frontend for the BriefReady AI evidence-grounded project
analysis workflow.

## Requirements

- Node.js 20+
- npm 10+
- A running BriefReady AI backend, or a compatible backend origin

## Install

```bash
npm ci
```

## Environment

Copy `.env.example` to `.env.local` and set the backend origin:

```bash
VITE_API_BASE_URL=http://localhost:8000
VITE_API_TIMEOUT_MS=75000
```

The value is the backend origin only. Do not append `/api/v1`.

`VITE_API_TIMEOUT_MS` is optional and defaults to 45 seconds in code. Set it
to `75000` when the backend uses `LLM_TIMEOUT_SECONDS=60` so network overhead
never cuts off canonical backend timeout responses before they reach the UI.

The frontend never receives provider credentials. The backend must allow the
frontend origin through its CORS configuration.

## Commands

```bash
npm run dev
npm run typecheck
npm run test
npm run build
npm run preview
```

The production build is written to `dist/` and can be deployed to Vercel or an
equivalent static host. Configure `VITE_API_BASE_URL` in the hosting provider
and ensure the backend CORS origins include the deployed frontend URL.
If the setting is missing or blank, only `https://brief-ready-ai-eight.vercel.app`
defaults to `https://briefready-api-hkxg.onrender.com`. Staging, previews and
local development still require an explicit API URL. A configured value always
takes precedence.

## Behavior

- Uses the [v2 review API](../docs/round3.md) for analysis and regeneration.
- Validates source, decisions, references, assessment and Unicode spans before rendering.
- Preserves the original request text after errors.
- Prevents duplicate submissions and protects current edits before a new
  analysis replaces the generated draft.
- Keeps generated analysis separate from user-edited brief, checklist and
  question drafts.
- Copies current edited state in readable Markdown/plaintext.
- Uses no mock or fixture response in production.
