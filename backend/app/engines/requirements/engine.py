"""Public evidence-grounded requirement analysis engine."""

import asyncio
import logging

from pydantic import ValidationError

from app.core.errors import AppError, ContractValidationError, ProviderError
from app.core.config import get_settings
from app.core.validation import validate_analysis
from app.engines.requirements.normalization import normalize_extraction
from app.engines.requirements.prompts import (
    SYSTEM_PROMPT,
    build_compatibility_user_prompt,
    build_extraction_user_prompt,
    build_repair_user_prompt_with_feedback,
)
from app.engines.requirements.provider import (
    ExtractionProvider,
    OpenAICompatibleProvider,
    ProviderAuthenticationError,
    ProviderNonRetryableError,
    ProviderRateLimitError,
    StructuredOutputUnsupported,
)
from app.schemas.models import AnalyzeRequest, AnalysisResult

logger = logging.getLogger(__name__)
_TRANSIENT_RETRY_DELAY_SECONDS = 1.0


def _schema_validation_feedback(error: ValidationError) -> str:
    """Build static field/type feedback without leaking raw client or model text."""
    details: list[str] = []
    for err in error.errors()[:5]:
        loc = ".".join(str(part) for part in err.get("loc", ()))
        err_type = str(err.get("type", "validation_error"))
        if loc:
            details.append(f"{loc} ({err_type})")
    allowed = (
        "Allowed categories: scope, objective, functionality, design, technical, "
        "content, responsibility, timeline, budget, constraint, acceptance, deployment, other. "
        "Allowed kinds: deliverable, constraint, exclusion, decision, context."
    )
    if details:
        return f"Schema validation failed at {', '.join(details)}. {allowed}"
    return f"Schema validation failed. {allowed}"


async def analyze_requirements(request_text: str) -> AnalysisResult:
    """Analyze a client request using the configured LLM provider."""
    try:
        payload = AnalyzeRequest(request_text=request_text)
    except ValidationError as exc:
        raise AppError("INVALID_INPUT") from exc

    settings = get_settings()
    if not settings.provider_configured:
        raise ProviderError("PROVIDER_NOT_CONFIGURED")

    provider = OpenAICompatibleProvider(settings)
    return await _analyze_with_provider(
        payload.request_text,
        provider,
        retry_delay_seconds=_TRANSIENT_RETRY_DELAY_SECONDS,
    )


async def _analyze_with_provider(
    request_text: str,
    provider: ExtractionProvider,
    *,
    retry_delay_seconds: float = 0.0,
) -> AnalysisResult:
    """Testable implementation with an injected provider."""
    compatibility_mode = False
    retry_reason = ""
    validation_feedback: str | None = None
    for attempt in range(2):
        if attempt == 0:
            user_prompt = build_extraction_user_prompt(request_text)
        elif compatibility_mode:
            user_prompt = build_compatibility_user_prompt(request_text)
        elif retry_reason == "provider":
            user_prompt = build_extraction_user_prompt(request_text)
        else:
            user_prompt = build_repair_user_prompt_with_feedback(
                request_text,
                validation_feedback,
            )

        try:
            raw = await provider.extract_json(
                SYSTEM_PROMPT,
                user_prompt,
                structured_output=not compatibility_mode,
            )
            result = normalize_extraction(raw, request_text)
            validate_analysis(result, request_text)
            return result
        except StructuredOutputUnsupported as error:
            if attempt == 0:
                compatibility_mode = True
                retry_reason = "compatibility"
                logger.info("requirements_retry reason=compatibility attempt=%d", attempt + 1)
                continue
            raise AppError("INVALID_MODEL_OUTPUT") from error
        except (ProviderAuthenticationError, ProviderRateLimitError, ProviderNonRetryableError):
            raise
        except ProviderError as error:
            if attempt == 0 and error.code in ("PROVIDER_TIMEOUT", "PROVIDER_UNAVAILABLE"):
                retry_reason = "provider"
                logger.info(
                    "requirements_retry reason=provider code=%s attempt=%d delay_s=%.2f",
                    error.code,
                    attempt + 1,
                    retry_delay_seconds,
                )
                if retry_delay_seconds > 0:
                    await asyncio.sleep(retry_delay_seconds)
                continue
            raise
        except AppError as error:
            if attempt == 0 and error.code == "INVALID_MODEL_OUTPUT":
                retry_reason = "validation"
                validation_feedback = (
                    "The prior response failed strict JSON or evidence validation. "
                    "Re-check the source before returning corrected JSON."
                )
                logger.info("requirements_retry reason=invalid_model_output attempt=%d", attempt + 1)
                continue
            raise AppError("INVALID_MODEL_OUTPUT")
        except ContractValidationError as error:
            if attempt == 0:
                retry_reason = "validation"
                validation_feedback = (
                    f"The prior response failed deterministic evidence validation: {error}. "
                    "Quote a single contiguous exact substring verbatim (never use '...' ellipses "
                    "and never splice words like 'Do not include B' from a list 'Do not include A, B, or C.'). "
                    "For multi-item exclusion lists, emit one kind='exclusion' item with the exact "
                    "full sentence as evidence, including negation, exclusions, or conflicting context. "
                    "Keep text closely aligned with exact source words "
                    "(keep 'our team' rather than 'client team'), put conditional/optional items "
                    "('may', 'could', 'maybe', 'if') in 'unclear', and use kind='exclusion' for "
                    "items starting with 'avoid', 'never', or 'do not' (including security exclusions)."
                )
                logger.info("requirements_retry reason=contract_validation detail=%r attempt=%d", str(error), attempt + 1)
                continue
            logger.warning("requirements_validation_failed detail=%r attempt=%d", str(error), attempt + 1)
            raise AppError("INVALID_MODEL_OUTPUT")
        except ValidationError as error:
            if attempt == 0:
                retry_reason = "validation"
                validation_feedback = _schema_validation_feedback(error)
                logger.info("requirements_retry reason=schema_validation attempt=%d", attempt + 1)
                continue
            logger.warning("requirements_schema_failed errors=%d attempt=%d", len(error.errors()), attempt + 1)
            raise AppError("INVALID_MODEL_OUTPUT")
        except (KeyError, TypeError, ValueError):
            if attempt == 0:
                retry_reason = "validation"
                validation_feedback = (
                    "The prior response failed deterministic evidence validation. "
                    "Check negation, exclusions, qualifier scope, quantities, dates, "
                    "responsibilities, and semantic support; remove unsupported claims."
                )
                logger.info("requirements_retry reason=value_error attempt=%d", attempt + 1)
                continue
            raise AppError("INVALID_MODEL_OUTPUT")

    raise AppError("INVALID_MODEL_OUTPUT")
