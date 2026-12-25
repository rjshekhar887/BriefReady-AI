# Requirement Extraction Engine

## Architecture

The public `analyze_requirements(request_text)` interface validates the request, loads shared backend settings, calls an OpenAI-compatible provider, strictly parses the provider JSON, verifies exact evidence, normalizes IDs, removes duplicate items, and returns the canonical `AnalysisResult`.

## Provider configuration

Configure these backend environment variables:

- `LLM_BASE_URL`: API root, including `/v1` when required
- `LLM_API_KEY`: bearer credential kept only on the backend
- `LLM_MODEL`: provider model name
- `LLM_TIMEOUT_SECONDS`: timeout in seconds, default `30`

The provider uses `/chat/completions`, bearer authorization, a JSON-object response format, and HTTPX timeouts. If a provider rejects `response_format`, the engine retries once with a JSON-only prompt and strict local parsing instead. This compatibility retry, transient provider retry, and invalid-output repair all share a hard limit of three provider calls per analysis.

The genuine provider smoke test is skipped by default, even when credentials are present. To explicitly permit a real (potentially billable) request, set `BRIEFREADY_RUN_LLM_SMOKE=1` in addition to the provider configuration variables.

## Evidence and classification

Confirmed and unclear items require exact, nonblank substrings of the original request. Missing items require null evidence. Validation checks local clause polarity, whether exclusion evidence retains its negation, conditional language, quantities, responsibilities, semantic text/evidence support, and prompt-control text. A nearby negative cue is associated only with the relevant feature within that clause; an unrelated excluded feature does not invalidate a positive feature in a separate clause. Unsupported evidence or malformed provider output causes an explicit `INVALID_MODEL_OUTPUT` result after the bounded repair attempt. Repair feedback uses fixed validation guidance and never includes raw provider errors or output.

Semantic correctness is not fully measurable deterministically. The prompt requires conservative extraction, and the implementation deliberately keeps vague, conditional, contradictory, and absent decisions unresolved rather than inventing facts.

The labelled fixture tests cover vague requests, e-commerce requests, exclusions, contradictory page counts, complete requests, duplicates, exact evidence, malformed output, missing evidence, repair limits, and provider failures.
