"""Public evidence-grounded requirement analysis engine."""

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
    StructuredOutputUnsupported,
)
from app.schemas.models import AnalyzeRequest, AnalysisResult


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
    return await _analyze_with_provider(payload.request_text, provider)


async def _analyze_with_provider(
    request_text: str,
    provider: ExtractionProvider,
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
                continue
            raise AppError("INVALID_MODEL_OUTPUT") from error
        except ProviderAuthenticationError:
            raise
        except ProviderError as error:
            if attempt == 0 and error.code in ("PROVIDER_TIMEOUT", "PROVIDER_UNAVAILABLE"):
                retry_reason = "provider"
                continue
            raise
        except AppError as error:
            if attempt == 0 and error.code == "INVALID_MODEL_OUTPUT":
                retry_reason = "validation"
                validation_feedback = (
                    "The prior response failed strict JSON or evidence validation. "
                    "Re-check the source before returning corrected JSON."
                )
                continue
            raise AppError("INVALID_MODEL_OUTPUT")
        except (ContractValidationError, ValidationError, KeyError, TypeError, ValueError):
            if attempt == 0:
                retry_reason = "validation"
                validation_feedback = (
                    "The prior response failed deterministic evidence validation. "
                    "Check negation, exclusions, qualifier scope, quantities, dates, "
                    "responsibilities, and semantic support; remove unsupported claims."
                )
                continue
            raise AppError("INVALID_MODEL_OUTPUT")

    raise AppError("INVALID_MODEL_OUTPUT")
