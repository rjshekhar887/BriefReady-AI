"""BriefReady AI application factory."""

import asyncio
import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from app.api.routes import router
from app.api.reviews import review_api
from app.core.config import get_settings
from app.core.diagnostics import AnalysisDiagnostics
from app.core.errors import AppError
from app.core.openapi import canonical_openapi
from app.core.security import (
    BodySizeLimitMiddleware,
    SecurityHeadersMiddleware,
    SlidingWindowRateLimiter,
)

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    # Description is part of the frozen v1 OpenAPI snapshot.
    app = FastAPI(
        title="BriefReady AI",
        version="1.0.0",
        description="Frozen v1 contract; phase-zero foundation, not a release.",
    )
    try:
        settings = get_settings()
        origins = settings.allowed_origins
        max_body_bytes = settings.max_request_body_bytes
        rate_limit_requests = settings.rate_limit_requests
        rate_limit_window = settings.rate_limit_window_seconds
        max_concurrent = settings.max_concurrent_analyses
    except ValidationError:
        logger.error("Invalid backend settings. Cross-origin access disabled.")
        origins = []
        max_body_bytes = 262_144
        rate_limit_requests = 15
        rate_limit_window = 60
        max_concurrent = 4

    app.state.rate_limiter = SlidingWindowRateLimiter(rate_limit_requests, rate_limit_window)
    app.state.analysis_semaphore = asyncio.Semaphore(max_concurrent)

    # Order matters: middleware added last runs outermost (CORS wraps guards and headers).
    app.add_middleware(AnalysisDiagnostics)
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=max_body_bytes)
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
        expose_headers=["X-Request-ID", "X-Analysis-Calls", "X-Analysis-Events"],
        allow_credentials=False,
    )

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, error: AppError) -> JSONResponse:
        logger.warning("endpoint=%s code=%s", request.scope["route"].name, error.code)
        return JSONResponse(
            status_code=error.status_code, content=error.response().model_dump(mode="json")
        )

    app.include_router(router)
    # Separate API and schema so existing v1 clients keep the exact frozen contract.
    reviews = review_api()
    reviews.state = app.state
    reviews.add_exception_handler(AppError, app_error_handler)
    app.mount("/api/v2", reviews)
    app.openapi = lambda: canonical_openapi(app)
    return app


app = create_app()
