from fastapi import APIRouter, FastAPI, Request
from starlette.concurrency import run_in_threadpool

from app.api.routes import SafeRoute, errors, guarded
from app.orchestrator.pipeline import analyze_project, configured_engines
from app.review.regenerate import RegenerateRequest, Review, regenerate, review
from app.schemas.models import AnalysisResult, AnalyzeRequest

router = APIRouter(route_class=SafeRoute)


@router.post("/analyze", response_model=Review, responses=errors(422, 500, 502, 503, 504))
async def analyze_review(payload: AnalyzeRequest, request: Request):
    engines = await run_in_threadpool(configured_engines)

    async def build():
        project = await analyze_project(payload.request_text, engines)
        base = AnalysisResult(
            original_request=project.original_request, requirements=project.requirements
        )
        return await run_in_threadpool(review, base, {})

    return await guarded(request, build)


@router.post("/regenerate", response_model=Review, responses=errors(422, 500, 503))
async def regenerate_review(payload: RegenerateRequest, request: Request):
    return await guarded(request, lambda: run_in_threadpool(regenerate, payload))


def review_api() -> FastAPI:
    app = FastAPI(title="BriefReady AI reviews", version="2.0.0")
    app.include_router(router)
    return app
