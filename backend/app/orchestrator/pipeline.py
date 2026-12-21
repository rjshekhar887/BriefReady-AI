"""Resolve optional engines lazily and validate both sides of each handoff."""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from importlib import import_module
from inspect import iscoroutinefunction, signature
from json import JSONDecodeError
from time import monotonic

import httpx
from pydantic import ValidationError

from app.core.config import get_settings
from app.core.errors import AppError, ContractValidationError
from app.core.validation import validate_analysis, validate_brief, validate_project
from app.schemas.models import AnalysisResult, BriefResult, ProjectResult

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Engines:
    analyze: Callable[[str], Awaitable[AnalysisResult]]
    generate: Callable[[AnalysisResult], BriefResult]


def _load(module: str, name: str, *, asynchronous: bool) -> Callable:
    try:
        engine = import_module(module)
    except ModuleNotFoundError as exc:
        if exc.name == module or (exc.name and module.startswith(exc.name + ".")):
            raise AppError("PROVIDER_UNAVAILABLE") from None
        raise  # A dependency inside an installed engine is broken.
    function = getattr(engine, name, None)
    if function is None:
        raise AppError("PROVIDER_UNAVAILABLE")
    if not callable(function) or iscoroutinefunction(function) != asynchronous:
        raise TypeError("Incompatible engine export")
    signature(function).bind(object())
    return function


def resolve_engines() -> Engines:
    return Engines(
        _load("app.engines.requirements.engine", "analyze_requirements", asynchronous=True),
        _load("app.engines.brief.engine", "generate_brief", asynchronous=False),
    )


def configured_engines() -> Engines:
    try:
        configured = get_settings().provider_configured
    except ValidationError:
        raise AppError("PROVIDER_NOT_CONFIGURED") from None
    if not configured:
        raise AppError("PROVIDER_NOT_CONFIGURED")
    return resolve_engines()


def _assemble(text: str, raw: AnalysisResult, engines: Engines) -> ProjectResult:
    # Revalidate even constructed or mutated instances. Keep our own source
    # snapshot so a synchronous generator cannot rewrite confirmed facts.
    if not isinstance(raw, AnalysisResult):
        raise AppError("INVALID_MODEL_OUTPUT")
    analysis = AnalysisResult.model_validate(raw)
    validate_analysis(analysis, text)
    generated = engines.generate(analysis.model_copy(deep=True))
    if not isinstance(generated, BriefResult):
        raise AppError("INVALID_MODEL_OUTPUT")
    brief = BriefResult.model_validate(generated)
    validate_brief(analysis, brief)  # Includes validate_brief_ids.
    result = ProjectResult(**analysis.model_dump(), **brief.model_dump())
    validate_project(result, text)
    return result


async def analyze_project(text: str, engines: Engines) -> ProjectResult:
    start = monotonic()
    stage = "requirements"
    try:
        async with asyncio.timeout(get_settings().llm_timeout_seconds):
            analysis = await engines.analyze(text)
            stage = "validation_and_brief"
            result = await asyncio.to_thread(_assemble, text, analysis, engines)
    except (TimeoutError, httpx.TimeoutException):
        raise AppError("PROVIDER_TIMEOUT") from None
    except httpx.HTTPError:
        raise AppError("PROVIDER_UNAVAILABLE") from None
    except (ValidationError, ContractValidationError, JSONDecodeError):
        raise AppError("INVALID_MODEL_OUTPUT") from None
    finally:
        logger.info("analysis stage=%s duration_ms=%.1f", stage, (monotonic() - start) * 1000)
    logger.info("analysis complete")
    return result
