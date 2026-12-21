"""BriefReady AI application factory."""

import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from app.api.routes import router
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.openapi import canonical_openapi

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    # Description is part of the frozen v1 OpenAPI snapshot.
    app = FastAPI(
        title="BriefReady AI",
        version="1.0.0",
        description="Frozen v1 contract; phase-zero foundation, not a release.",
    )
    try:
        origins = get_settings().allowed_origins
    except ValidationError:
        logger.error("Invalid backend settings. Cross-origin access disabled.")
        origins = []
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
        allow_credentials=False,
    )

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, error: AppError) -> JSONResponse:
        logger.warning("endpoint=%s code=%s", request.scope["route"].name, error.code)
        return JSONResponse(
            status_code=error.status_code, content=error.response().model_dump(mode="json")
        )

    app.include_router(router)
    app.openapi = lambda: canonical_openapi(app)
    return app


app = create_app()
