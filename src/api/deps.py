"""Dépendances FastAPI."""

from __future__ import annotations

from fastapi import Header, HTTPException, Request

from api.catalog import load_catalog
from api.rate_limit import RateLimiter
from api.schemas import CodeInfo
from api.services import EvalService, FeedbackStore, IngestService
from rag.pipeline import RAGPipeline


def get_pipeline(request: Request) -> RAGPipeline:
    """Fournit le pipeline RAG, en le construisant à la première requête si besoin."""
    pipeline = getattr(request.app.state, "pipeline", None)
    if pipeline is None:
        try:
            from rag.factory import build_pipeline

            pipeline = build_pipeline()
            request.app.state.pipeline = pipeline
        except Exception as exc:
            request.app.state.pipeline_error = str(exc)
            raise HTTPException(
                status_code=503,
                detail={
                    "code": "SERVICE_UNAVAILABLE",
                    "message": f"Pipeline non configuré : {exc}",
                },
            ) from exc
    return pipeline


def get_catalog(request: Request) -> list[CodeInfo]:
    """Fournit le catalogue de codes depuis l'état de l'application ou le charge par défaut."""
    catalog = getattr(request.app.state, "catalog", None)
    if catalog is None:
        return load_catalog()
    return catalog


def get_feedback_store(request: Request) -> FeedbackStore:
    """Fournit le stockage de feedback de l'application."""
    return request.app.state.feedback_store


def get_rate_limiter(request: Request) -> RateLimiter:
    """Fournit le limiteur de débit de l'application."""
    return request.app.state.rate_limiter


def get_ingest_service(request: Request) -> IngestService:
    """Fournit le service d'ingestion ou lève une erreur 503 s'il n'est pas configuré."""
    service = getattr(request.app.state, "ingest_service", None)
    if service is None:
        raise HTTPException(
            status_code=503,
            detail={"code": "SERVICE_UNAVAILABLE", "message": "Ingestion non configurée."},
        )
    return service


def get_eval_service(request: Request) -> EvalService:
    """Fournit le service d'évaluation ou lève une erreur 503 s'il n'est pas configuré."""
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
    """Vérifie la clé admin fournie et lève une erreur 401 si elle est absente ou invalide."""
    expected = getattr(request.app.state, "admin_key", "")
    if not expected or x_admin_key != expected:
        raise HTTPException(
            status_code=401,
            detail={"code": "UNAUTHORIZED", "message": "Clé admin invalide ou absente."},
        )
