"""Asynchronous OpenAI-compatible LLM provider adapter."""

import json
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import logging
from time import monotonic
from typing import Any, Protocol, get_args
from urllib.parse import urlsplit

from app.schemas.models import Category, Kind

import httpx

from app.core.config import Settings, get_settings
from app.core.diagnostics import trace_id
from app.core.errors import AppError, ProviderError

logger = logging.getLogger(__name__)


def _gemini_format() -> dict:
    # Inline rather than $ref for Gemini's OpenAI compatibility endpoint.
    fields = {
        "category": {"type": "string", "enum": list(get_args(Category))},
        "kind": {"type": "string", "enum": list(get_args(Kind))},
        "text": {"type": "string"},
        "evidence": {"type": "string"},
        "reason": {"type": "string"},
    }
    item = {
        "type": "object",
        "properties": fields,
        "required": list(fields),
        "additionalProperties": False,
    }
    groups = {name: {"type": "array", "items": item} for name in ("confirmed", "unclear")}
    # Absence cannot have a source span. RawRequirement supplies None when
    # omitted, so Gemini cannot attach unrelated evidence to missing decisions.
    absent = {key: value for key, value in fields.items() if key != "evidence"}
    groups["missing"] = {
        "type": "array",
        "items": {**item, "properties": absent, "required": list(absent)},
    }
    schema = {
        "type": "object",
        "properties": groups,
        "required": list(groups),
        "additionalProperties": False,
    }
    return {
        "type": "json_schema",
        "json_schema": {"name": "requirements", "strict": True, "schema": schema},
    }


class TruncatedOutput(AppError):
    """Provider reached its token limit before finishing."""


class ProviderRequestRejected(ProviderError):
    """A permanent bad request cannot be repaired by repeating extraction."""


class StructuredOutputUnsupported(Exception):
    """The provider does not support OpenAI-compatible response_format."""


class ProviderAuthenticationError(ProviderError):
    """Provider credentials were rejected; do not retry the request."""


class TemporaryHTTPError(ProviderError):
    def __init__(self, response: httpx.Response, code="PROVIDER_UNAVAILABLE"):
        super().__init__(code)
        self.status = response.status_code
        self.retry_after = _retry_after(response.headers.get("Retry-After", "").strip())


def _retry_after(value: str) -> float:
    if value.isascii() and value.isdigit():
        return float(value)
    try:
        target = parsedate_to_datetime(value)
        return max(0.0, (target - datetime.now(timezone.utc)).total_seconds())
    except (TypeError, ValueError, OverflowError):
        return 0.0


class ProviderRateLimitError(TemporaryHTTPError):
    """Provider rate limit reached; do not retry immediately."""


class ProviderNonRetryableError(ProviderError):
    """Provider configuration/model failure (e.g. HTTP 404); do not retry."""


class ExtractionProvider(Protocol):
    async def extract_json(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        structured_output: bool = True,
    ) -> dict[str, Any]: ...


class OpenAICompatibleProvider:
    def __init__(self, settings: Settings | None = None, client: httpx.AsyncClient | None = None):
        self.settings = settings or get_settings()
        self._client = client

    async def extract_json(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        structured_output: bool = True,
        model: str | None = None,
        timeout_seconds: float | None = None,
    ) -> dict[str, Any]:
        if not self.settings.provider_configured:
            raise ProviderError("PROVIDER_NOT_CONFIGURED")

        active_model = (model or self.settings.llm_model).strip()
        active_timeout = (
            timeout_seconds
            if timeout_seconds is not None and timeout_seconds > 0
            else self.settings.llm_timeout_seconds
        )
        base_url = self.settings.llm_base_url.rstrip("/")
        url = f"{base_url}/chat/completions"
        api_key = self.settings.llm_api_key.get_secret_value()
        payload = {
            "model": active_model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0,
        }
        gemini = urlsplit(base_url).hostname == "generativelanguage.googleapis.com"
        if gemini:
            payload["max_tokens"] = 16384
        if structured_output:
            payload["response_format"] = _gemini_format() if gemini else {"type": "json_object"}
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

        started = monotonic()
        try:
            if self._client is not None:
                response = await self._client.post(
                    url,
                    json=payload,
                    headers=headers,
                    timeout=active_timeout,
                )
            else:
                async with httpx.AsyncClient(timeout=httpx.Timeout(active_timeout)) as client:
                    response = await client.post(url, json=payload, headers=headers)
        except httpx.TimeoutException as exc:
            logger.warning(
                "provider_request_failed model=%s error=%s duration_ms=%.1f",
                active_model,
                type(exc).__name__,
                (monotonic() - started) * 1000,
            )
            raise ProviderError("PROVIDER_TIMEOUT") from exc
        except httpx.TransportError as exc:
            logger.warning(
                "provider_request_failed model=%s error=%s duration_ms=%.1f",
                active_model,
                type(exc).__name__,
                (monotonic() - started) * 1000,
            )
            raise ProviderError("PROVIDER_UNAVAILABLE") from exc

        elapsed_ms = (monotonic() - started) * 1000
        logging.getLogger("uvicorn.error").info(
            "provider_response request_id=%s provider=%s status=%d duration_ms=%.1f",
            trace_id(), "gemini" if gemini else "compatible", response.status_code, elapsed_ms,
        )
        if response.status_code == 408 or response.status_code == 504:
            logger.warning(
                "provider_http_error model=%s status=%d duration_ms=%.1f",
                active_model,
                response.status_code,
                elapsed_ms,
            )
            raise TemporaryHTTPError(response, "PROVIDER_TIMEOUT")
        if response.status_code == 429:
            logger.warning(
                "provider_http_error model=%s status=%d duration_ms=%.1f",
                active_model,
                response.status_code,
                elapsed_ms,
            )
            raise ProviderRateLimitError(response)
        if response.status_code in (401, 403):
            logger.warning(
                "provider_http_error model=%s status=%d duration_ms=%.1f",
                active_model,
                response.status_code,
                elapsed_ms,
            )
            raise ProviderAuthenticationError("PROVIDER_UNAVAILABLE")
        if response.status_code == 404:
            logger.warning(
                "provider_http_error model=%s status=%d duration_ms=%.1f",
                active_model,
                response.status_code,
                elapsed_ms,
            )
            raise ProviderNonRetryableError("PROVIDER_UNAVAILABLE")
        if response.status_code in (400, 422):
            if structured_output and _unsupported_response_format(response):
                logger.info(
                    "provider_structured_output_unsupported model=%s status=%d duration_ms=%.1f",
                    active_model,
                    response.status_code,
                    elapsed_ms,
                )
                raise StructuredOutputUnsupported
            logger.warning(
                "provider_http_error model=%s status=%d duration_ms=%.1f",
                active_model,
                response.status_code,
                elapsed_ms,
            )
            raise ProviderRequestRejected("PROVIDER_UNAVAILABLE")
        if response.status_code >= 500:
            logger.warning(
                "provider_http_error model=%s status=%d duration_ms=%.1f",
                active_model,
                response.status_code,
                elapsed_ms,
            )
            raise TemporaryHTTPError(response)
        if not 200 <= response.status_code < 300:
            logger.warning(
                "provider_http_error model=%s status=%d duration_ms=%.1f",
                active_model,
                response.status_code,
                elapsed_ms,
            )
            raise ProviderRequestRejected("PROVIDER_UNAVAILABLE")

        try:
            provider_payload = response.json()
            choice = provider_payload["choices"][0]
            content = choice["message"]["content"]
            finish_reason = choice.get("finish_reason")
            usage = provider_payload.get("usage") or {}
            if not isinstance(usage, dict):
                usage = {}
            usage = {key: value for key, value in usage.items() if type(value) is int}
            if finish_reason not in ("length", "stop", "content_filter", None):
                finish_reason = "other"
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            logger.warning(
                "provider_payload_malformed model=%s duration_ms=%.1f",
                active_model,
                elapsed_ms,
            )
            raise AppError("INVALID_MODEL_OUTPUT") from exc

        logger.info(
            "provider_request_ok model=%s status=%d duration_ms=%.1f finish_reason=%s prompt_tokens=%s completion_tokens=%s",
            active_model,
            response.status_code,
            elapsed_ms,
            finish_reason,
            usage.get("prompt_tokens"),
            usage.get("completion_tokens"),
        )
        if finish_reason == "length":
            logger.warning(
                "provider_output_truncated model=%s completion_tokens=%s",
                active_model,
                usage.get("completion_tokens"),
            )
            raise TruncatedOutput("INVALID_MODEL_OUTPUT")

        if isinstance(content, list):
            content = "".join(
                part.get("text", "") if isinstance(part, dict) else str(part) for part in content
            )
        if not isinstance(content, str):
            raise AppError("INVALID_MODEL_OUTPUT")

        text = content.strip().removeprefix("\ufeff").strip()
        if text.startswith("```"):
            lines = text.splitlines()
            if lines and lines[0].strip().startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            text = "\n".join(lines).strip()
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            logger.warning(
                "provider_json_decode_failed model=%s finish_reason=%s content_len=%d",
                active_model,
                finish_reason,
                len(text),
            )
            raise AppError("INVALID_MODEL_OUTPUT") from exc
        if not isinstance(parsed, dict):
            raise AppError("INVALID_MODEL_OUTPUT")
        return parsed

    async def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        structured_output: bool = True,
    ) -> dict[str, Any]:
        return await self.extract_json(
            system_prompt,
            user_prompt,
            structured_output=structured_output,
        )


def _unsupported_response_format(response: httpx.Response) -> bool:
    try:
        detail = response.json()
    except ValueError:
        return False
    description = str(detail).lower()
    return any(
        key in description
        for key in (
            "response_format",
            "json_object",
            "json_schema",
            "responseschema",
            "response_schema",
        )
    )
