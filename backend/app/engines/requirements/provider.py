"""Asynchronous OpenAI-compatible LLM provider adapter."""

from typing import Any, Protocol

import httpx

from app.core.config import Settings, get_settings
from app.core.errors import AppError, ProviderError


class StructuredOutputUnsupported(Exception):
    """The provider does not support OpenAI-compatible response_format."""


class ProviderAuthenticationError(ProviderError):
    """Provider credentials were rejected; do not retry the request."""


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
    ) -> dict[str, Any]:
        if not self.settings.provider_configured:
            raise ProviderError("PROVIDER_NOT_CONFIGURED")

        base_url = self.settings.llm_base_url.rstrip("/")
        url = f"{base_url}/chat/completions"
        api_key = self.settings.llm_api_key.get_secret_value()
        payload = {
            "model": self.settings.llm_model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0,
        }
        if structured_output:
            payload["response_format"] = {"type": "json_object"}
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

        try:
            if self._client is not None:
                response = await self._client.post(
                    url,
                    json=payload,
                    headers=headers,
                    timeout=self.settings.llm_timeout_seconds,
                )
            else:
                async with httpx.AsyncClient(
                    timeout=httpx.Timeout(self.settings.llm_timeout_seconds)
                ) as client:
                    response = await client.post(url, json=payload, headers=headers)
        except httpx.TimeoutException as exc:
            raise ProviderError("PROVIDER_TIMEOUT") from exc
        except httpx.TransportError as exc:
            raise ProviderError("PROVIDER_UNAVAILABLE") from exc

        if response.status_code == 408 or response.status_code == 504:
            raise ProviderError("PROVIDER_TIMEOUT")
        if response.status_code == 429:
            raise ProviderError("PROVIDER_UNAVAILABLE")
        if response.status_code in (401, 403):
            raise ProviderAuthenticationError("PROVIDER_UNAVAILABLE")
        if response.status_code in (400, 422):
            if structured_output and _unsupported_response_format(response):
                raise StructuredOutputUnsupported
            raise AppError("INVALID_MODEL_OUTPUT")
        if response.status_code >= 500:
            raise ProviderError("PROVIDER_UNAVAILABLE")
        if not 200 <= response.status_code < 300:
            raise ProviderError("PROVIDER_UNAVAILABLE")

        try:
            provider_payload = response.json()
            content = provider_payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise AppError("INVALID_MODEL_OUTPUT") from exc

        if isinstance(content, list):
            content = "".join(
                part.get("text", "") if isinstance(part, dict) else str(part)
                for part in content
            )
        if not isinstance(content, str):
            raise AppError("INVALID_MODEL_OUTPUT")

        import json

        text = content.strip()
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
    return "response_format" in description or "json_object" in description

