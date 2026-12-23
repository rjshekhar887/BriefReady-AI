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
        # Keep the frozen v1 422 description consistent across Python 3.11-3.13+
        # (Python 3.13 changed HTTPStatus(422).phrase to "Unprocessable Content").
        for path_item in schema.get("paths", {}).values():
            for operation in path_item.values():
                if isinstance(operation, dict):
                    resp_422 = operation.get("responses", {}).get("422")
                    if isinstance(resp_422, dict) and resp_422.get("description") == "Unprocessable Content":
                        resp_422["description"] = "Unprocessable Entity"
        app.openapi_schema = schema
    return app.openapi_schema
