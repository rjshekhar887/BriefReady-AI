import logging
from typing import Literal

from fastapi import APIRouter, Request
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from pydantic import BaseModel
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.responses import Response

from app.core.errors import AppError
from app.core.security import SlidingWindowRateLimiter, client_identifier
from app.orchestrator.pipeline import analyze_project, configured_engines
from app.schemas.models import AnalyzeRequest, ErrorResponse, ProjectResult

logger = logging.getLogger(__name__)


class SafeRoute(APIRoute):
    """Sanitize exceptions before ASGI server traceback logging and CORS."""

    def get_route_handler(self):
        handle = super().get_route_handler()

        async def safe(request: Request) -> Response:
            try:
                return await handle(request)
            except AppError:
                raise
            except RequestValidationError:
                raise AppError("INVALID_INPUT") from None
            except HTTPException as exc:
                # FastAPI uses 400 for body decoding failures such as invalid UTF-8.
                if exc.status_code == 400:
                    raise AppError("INVALID_INPUT") from None
                raise AppError("INTERNAL_ERROR") from None
            except Exception as exc:  # noqa: BLE001 - last API boundary before server traceback logging
                logger.error("unexpected failure type=%s", type(exc).__name__)
                raise AppError("INTERNAL_ERROR") from None

        return safe


router = APIRouter(route_class=SafeRoute)


class HealthResponse(BaseModel):
    status: Literal["ok"]


class ReadyResponse(BaseModel):
    status: Literal["ready"]


def errors(*codes: int) -> dict:
    return {code: {"model": ErrorResponse} for code in codes}


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(status="ok")


@router.get("/ready", response_model=ReadyResponse, responses=errors(503, 500))
async def ready() -> ReadyResponse:
    await run_in_threadpool(configured_engines)
    return ReadyResponse(status="ready")


@router.post("/api/v1/analyze", response_model=ProjectResult, responses=errors(422, 503, 504, 502, 500))
async def analyze(payload: AnalyzeRequest, request: Request) -> ProjectResult | JSONResponse:
    # Resolve only after body validation, so invalid input always wins over 503.
    engines = await run_in_threadpool(configured_engines)
    return await guarded(request, lambda: analyze_project(payload.request_text, engines))


async def guarded(request: Request, operation):
    limiter: SlidingWindowRateLimiter = request.app.state.rate_limiter
    allowed, retry_after = limiter.allow(client_identifier(request.scope.get("client")))
    if not allowed:
        logger.warning("endpoint=analyze code=RATE_LIMITED retry_after=%s", retry_after)
        err = AppError("PROVIDER_UNAVAILABLE")
        return JSONResponse(
            status_code=err.status_code,
            content=err.response().model_dump(mode="json"),
            headers={"Retry-After": str(retry_after)},
        )
    semaphore = request.app.state.analysis_semaphore
    if semaphore.locked():
        logger.warning("endpoint=analyze code=CONCURRENCY_LIMITED")
        err = AppError("PROVIDER_UNAVAILABLE")
        return JSONResponse(
            status_code=err.status_code,
            content=err.response().model_dump(mode="json"),
            headers={"Retry-After": "5"},
        )
    async with semaphore:
        return await operation()
