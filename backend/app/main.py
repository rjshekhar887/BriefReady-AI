"""Phase-zero API: explicit unavailable analysis, no production mocks."""
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Literal

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.openapi import canonical_openapi
from app.schemas.models import AnalyzeRequest, ErrorResponse, ProjectResult

class HealthResponse(BaseModel):
    status: Literal["ok"]

class ReadyResponse(BaseModel):
    status: Literal["ready"]

def errors(*codes: int) -> dict:
    return {code: {"model": ErrorResponse} for code in codes}

def create_app() -> FastAPI:
    app = FastAPI(title="BriefReady AI", version="1.0.0", description="Frozen v1 contract; phase-zero foundation, not a release.")
    app.add_middleware(CORSMiddleware, allow_origins=get_settings().allowed_origins, allow_methods=["GET", "POST"], allow_headers=["Content-Type"], allow_credentials=False)

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, error: AppError):
        return JSONResponse(status_code=error.status_code, content=error.response().model_dump(mode="json"))

    @app.exception_handler(RequestValidationError)
    async def input_error_handler(request: Request, error: RequestValidationError):
        safe = AppError("INVALID_INPUT")
        return JSONResponse(status_code=safe.status_code, content=safe.response().model_dump(mode="json"))

    @app.exception_handler(Exception)
    async def unexpected_error_handler(request: Request, error: Exception):
        safe = AppError("INTERNAL_ERROR")
        return JSONResponse(status_code=safe.status_code, content=safe.response().model_dump(mode="json"))

    @app.get("/health", response_model=HealthResponse)
    async def health() -> HealthResponse:
        return HealthResponse(status="ok")

    @app.get("/ready", response_model=ReadyResponse, responses=errors(503, 500))
    async def ready() -> ReadyResponse:
        if not get_settings().provider_configured:
            raise AppError("PROVIDER_NOT_CONFIGURED")
        # Configuration alone cannot make unimplemented engines ready.
        raise AppError("PROVIDER_UNAVAILABLE")

    @app.post("/api/v1/analyze", response_model=ProjectResult, responses=errors(422, 503, 504, 502, 500))
    async def analyze(payload: AnalyzeRequest) -> ProjectResult:
        if not get_settings().provider_configured:
            raise AppError("PROVIDER_NOT_CONFIGURED")
        raise AppError("PROVIDER_UNAVAILABLE")

    app.openapi = lambda: canonical_openapi(app)
    return app

app = create_app()
