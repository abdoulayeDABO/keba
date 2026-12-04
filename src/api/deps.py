"""Dépendances FastAPI."""

from __future__ import annotations

from fastapi import Header, HTTPException, Request

from api.catalog import load_catalog
from api.rate_limit import RateLimiter
from api.schemas import CodeInfo
from api.services import EvalService, FeedbackStore, IngestService
from rag.pipeline import RAGPipeline


def get_pipeline(request: Request) -> RAGPipeline:
    pipeline = getattr(request.app.state, "pipeline", None)
    if pipeline is None:
        raise HTTPException(
            status_code=503,
            detail={"code": "SERVICE_UNAVAILABLE", "message": "Pipeline non configuré."},
        )
    return pipeline


def get_catalog(request: Request) -> list[CodeInfo]:
    catalog = getattr(request.app.state, "catalog", None)
    if catalog is None:
        return load_catalog()
    return catalog


def get_feedback_store(request: Request) -> FeedbackStore:
    return request.app.state.feedback_store


def get_rate_limiter(request: Request) -> RateLimiter:
    return request.app.state.rate_limiter


def get_ingest_service(request: Request) -> IngestService:
    service = getattr(request.app.state, "ingest_service", None)
    if service is None:
        raise HTTPException(
            status_code=503,
            detail={"code": "SERVICE_UNAVAILABLE", "message": "Ingestion non configurée."},
        )
    return service


def get_eval_service(request: Request) -> EvalService:
    service = getattr(request.app.state, "eval_service", None)
    if service is None:
        raise HTTPException(
            status_code=503,
            detail={"code": "SERVICE_UNAVAILABLE", "message": "Évaluation non configurée."},
        )
    return service


def require_admin(
    request: Request,
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
) -> None:
    expected = getattr(request.app.state, "admin_key", "")
    if not expected or x_admin_key != expected:
        raise HTTPException(
            status_code=401,
            detail={"code": "UNAUTHORIZED", "message": "Clé admin invalide ou absente."},
        )
