"""Application FastAPI de Kebaa."""

from __future__ import annotations

import os

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from api.catalog import load_catalog
from api.rate_limit import RateLimiter
from api.routes import admin, codes, feedback, health, query
from api.schemas import CodeInfo
from api.services import EvalService, FeedbackStore, IngestService
from indexing.manifest import IndexManifest
from rag.pipeline import RAGPipeline


def create_app(
    *,
    pipeline: RAGPipeline | None = None,
    catalog: list[CodeInfo] | None = None,
    feedback_store: FeedbackStore | None = None,
    ingest_service: IngestService | None = None,
    eval_service: EvalService | None = None,
    admin_key: str | None = None,
    rate_limiter: RateLimiter | None = None,
    index_manifest: IndexManifest | None = None,
) -> FastAPI:
    app = FastAPI(
        title="Kebaa — Assistant juridique sénégalais",
        version="0.1.0",
    )

    app.state.pipeline = pipeline
    app.state.catalog = catalog if catalog is not None else load_catalog()
    app.state.feedback_store = feedback_store or FeedbackStore()
    app.state.ingest_service = ingest_service
    app.state.eval_service = eval_service or EvalService()
    app.state.admin_key = admin_key if admin_key is not None else os.getenv("ADMIN_API_KEY", "")
    app.state.rate_limiter = rate_limiter or RateLimiter()
    app.state.index_manifest = index_manifest

    origins = [
        origin.strip()
        for origin in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",")
        if origin.strip()
    ]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "Accept", "X-Admin-Key"],
    )

    app.include_router(health.router, prefix="/api/v1")
    app.include_router(codes.router, prefix="/api/v1")
    app.include_router(query.router, prefix="/api/v1")
    app.include_router(feedback.router, prefix="/api/v1")
    app.include_router(admin.router, prefix="/api/v1")

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=400,
            content={
                "code": "BAD_REQUEST",
                "message": "Requête invalide.",
                "details": {"errors": exc.errors()},
            },
        )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(
        request: Request, exc: HTTPException
    ) -> JSONResponse:
        detail = exc.detail
        if isinstance(detail, dict):
            payload = {
                "code": detail.get("code", "HTTP_ERROR"),
                "message": detail.get("message", "Erreur HTTP."),
            }
        else:
            payload = {"code": "HTTP_ERROR", "message": str(detail)}
        return JSONResponse(status_code=exc.status_code, content=payload)

    return app


app = create_app()
