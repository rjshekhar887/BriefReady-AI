"""Canonical OpenAPI includes standalone internal engine models."""
from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi
from pydantic.json_schema import models_json_schema
from app.schemas.models import AnalysisResult, BriefResult

def canonical_openapi(app: FastAPI) -> dict:
    if app.openapi_schema is None:
        schema = get_openapi(title=app.title, version=app.version, description=app.description, routes=app.routes)
        _, internal = models_json_schema([(AnalysisResult, "validation"), (BriefResult, "validation")], ref_template="#/components/schemas/{model}")
        components = schema.setdefault("components", {}).setdefault("schemas", {})
        for name, definition in internal["$defs"].items():
            components.setdefault(name, definition)
        app.openapi_schema = schema
    return app.openapi_schema
