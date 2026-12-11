"""Routes d'administration protégées par X-Admin-Key."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from api.deps import get_eval_service, get_ingest_service, require_admin
from api.schemas import EvalReport, EvalRequest, IngestReport, IngestRequest
from api.services import EvalService, IngestService

router = APIRouter(tags=["admin"], dependencies=[Depends(require_admin)])


@router.post("/ingest", response_model=IngestReport)
def ingest(
    payload: IngestRequest | None = None,
    service: IngestService = Depends(get_ingest_service),
) -> IngestReport:
    """Déclenche une ingestion et retourne son rapport, ou une erreur 409 si déjà en cours."""
    request = payload or IngestRequest()
    try:
        return service.run(force=request.force, documents=request.documents)
    except RuntimeError as exc:
        raise HTTPException(
            status_code=409,
            detail={"code": "INGEST_IN_PROGRESS", "message": str(exc)},
        ) from exc


@router.post("/eval", response_model=EvalReport)
def run_evaluation(
    payload: EvalRequest | None = None,
    service: EvalService = Depends(get_eval_service),
) -> EvalReport:
    """Lance l'évaluation demandée et retourne son rapport de métriques."""
    return service.run(payload or EvalRequest())
