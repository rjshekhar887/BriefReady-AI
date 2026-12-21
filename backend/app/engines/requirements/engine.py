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
    build_repair_user_prompt,
)
from app.engines.requirements.provider import (
    ExtractionProvider,
    OpenAICompatibleProvider,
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
    for attempt in range(2):
        if attempt == 0:
            user_prompt = build_extraction_user_prompt(request_text)
        elif compatibility_mode:
            user_prompt = build_compatibility_user_prompt(request_text)
        else:
            user_prompt = build_repair_user_prompt(request_text)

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
                continue
            raise AppError("INVALID_MODEL_OUTPUT") from error
        except ProviderError as error:
            if attempt == 0 and error.code in ("PROVIDER_TIMEOUT", "PROVIDER_UNAVAILABLE"):
                continue
            raise
        except AppError as error:
            if attempt == 0 and error.code == "INVALID_MODEL_OUTPUT":
                continue
            raise AppError("INVALID_MODEL_OUTPUT")
        except (ContractValidationError, ValidationError, KeyError, TypeError, ValueError):
            if attempt == 0:
                continue
            raise AppError("INVALID_MODEL_OUTPUT")

    raise AppError("INVALID_MODEL_OUTPUT")
