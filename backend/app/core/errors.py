"""Safe errors crossing the shared engine/API boundary."""
from app.schemas.models import ErrorCode, ErrorDetail, ErrorResponse

ERROR_STATUS: dict[ErrorCode, int] = {
    "INVALID_INPUT": 422,
    "PROVIDER_NOT_CONFIGURED": 503,
    "PROVIDER_TIMEOUT": 504,
    "PROVIDER_UNAVAILABLE": 503,
    "INVALID_MODEL_OUTPUT": 502,
    "INTERNAL_ERROR": 500,
}
ERROR_MESSAGES: dict[ErrorCode, str] = {
    "INVALID_INPUT": "Enter a nonblank project request of at most 10000 characters.",
    "PROVIDER_NOT_CONFIGURED": "The analysis provider is not configured.",
    "PROVIDER_TIMEOUT": "Analysis timed out. Please try again.",
    "PROVIDER_UNAVAILABLE": "Analysis is temporarily unavailable.",
    "INVALID_MODEL_OUTPUT": "The analysis could not be validated. Please try again.",
    "INTERNAL_ERROR": "An unexpected error occurred.",
}
RETRYABLE = {"PROVIDER_TIMEOUT", "PROVIDER_UNAVAILABLE", "INVALID_MODEL_OUTPUT"}

class ContractValidationError(ValueError):
    """A structural or referential contract invariant was violated."""
    field_path: str = ""

class AppError(Exception):
    """Structured application failure; use only canonical codes."""
    def __init__(self, code: ErrorCode):
        self.code = code
        super().__init__(ERROR_MESSAGES[code])

    @property
    def status_code(self) -> int:
        return ERROR_STATUS[self.code]

    def response(self) -> ErrorResponse:
        return ErrorResponse(error=ErrorDetail(code=self.code, message=ERROR_MESSAGES[self.code], retryable=self.code in RETRYABLE))

class ProviderError(AppError):
    """Provider/configuration failure (never include raw provider data)."""
