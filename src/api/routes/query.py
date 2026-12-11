"""Route de question/réponse avec support SSE."""

from __future__ import annotations

import json
import time
import uuid
from collections.abc import AsyncIterator, Mapping
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse

from api.catalog import code_filter_values
from api.deps import get_pipeline, get_rate_limiter
from api.rate_limit import RateLimiter
from api.schemas import Citation, QueryRequest, QueryResponse
from generation.citation_checker import CitationCheck
from generation.prompt_builder import Source
from rag.pipeline import DISCLAIMER, RAGAnswer, RAGPipeline

router = APIRouter(tags=["query"])


def _filters(payload: QueryRequest) -> dict[str, Any]:
    """Construit les filtres de recherche à partir des codes et du statut demandés."""
    filters: dict[str, Any] = {}
    if payload.codes:
        filters["code"] = code_filter_values(payload.codes)
    if payload.statut == "en_vigueur":
        filters["status"] = "final"
    elif payload.statut == "projet":
        filters["status"] = "projet"
    return filters


def _citation(
    source: Source,
    index: int,
    check: CitationCheck | None,
) -> Citation:
    """Convertit une source du pipeline en citation, en indiquant si elle est vérifiée."""
    verified = check is not None and index in check.valid
    return Citation(
        article=source.article or "",
        code=source.code or "",
        page=source.page,
        source_url=source.url,
        statut=source.statut,
        verified=verified,
        excerpt=source.text[:300],
    )


def _sse(event_type: str, data: Any) -> str:
    """Formate un événement au format Server-Sent Events."""
    return f"data: {json.dumps({'type': event_type, 'data': data}, ensure_ascii=False)}\n\n"


@router.post("/query", response_model=QueryResponse)
def query(
    payload: QueryRequest,
    request: Request,
    pipeline: RAGPipeline = Depends(get_pipeline),
    limiter: RateLimiter = Depends(get_rate_limiter),
) -> QueryResponse | StreamingResponse:
    """Traite une question, en flux SSE ou en réponse JSON, après vérification du débit."""
    client_key = request.client.host if request.client else "inconnu"
    if not limiter.allow(client_key):
        raise HTTPException(
            status_code=429,
            detail={
                "code": "TOO_MANY_REQUESTS",
                "message": "Limite de débit atteinte.",
            },
        )

    filters = _filters(payload)
    history = [turn.model_dump() for turn in payload.history]
    accept = request.headers.get("accept", "")
    if payload.stream and "text/event-stream" in accept:
        return StreamingResponse(
            _stream(pipeline, payload, history, filters),
            media_type="text/event-stream",
        )

    started_at = time.perf_counter()
    outcome = pipeline.answer(
        payload.question,
        history=history,
        filters=filters,
    )
    latency_ms = int((time.perf_counter() - started_at) * 1000)
    return _json_response(outcome, payload, latency_ms)


def _json_response(
    outcome: RAGAnswer,
    payload: QueryRequest,
    latency_ms: int,
) -> QueryResponse:
    """Construit la réponse JSON complète à partir du résultat du pipeline."""
    return QueryResponse(
        answer_id=str(uuid.uuid4()),
        conversation_id=payload.conversation_id or str(uuid.uuid4()),
        answer=outcome.answer,
        citations=[
            _citation(source, index, outcome.citation_check)
            for index, source in enumerate(outcome.sources, start=1)
        ],
        refused=outcome.refused,
        disclaimer=DISCLAIMER,
        latency_ms=latency_ms,
    )


async def _stream(
    pipeline: RAGPipeline,
    payload: QueryRequest,
    history: list[dict[str, str]],
    filters: Mapping[str, Any],
) -> AsyncIterator[str]:
    """Génère le flux SSE des citations puis des tokens de la réponse."""
    try:
        prepared = pipeline.prepare(
            payload.question,
            history=history,
            filters=filters,
        )
    except Exception:  # noqa: BLE001 - on renvoie une erreur SSE lisible
        yield _sse(
            "error",
            {
                "code": "RETRIEVAL_ERROR",
                "message": "La recherche a échoué. Veuillez réessayer.",
            },
        )
        return

    if prepared.refused:
        yield _sse(
            "error",
            {
                "code": "NO_SOURCES",
                "message": "Aucune source pertinente dans le corpus.",
            },
        )
        return

    for index, source in enumerate(prepared.sources, start=1):
        yield _sse(
            "citation",
            {
                "index": index,
                "article": source.article or "",
                "code": source.code or "",
                "page": source.page,
                "source_url": source.url,
                "statut": source.statut,
                "excerpt": source.text[:300],
            },
        )

    try:
        for token in pipeline.stream_prepared(prepared):
            yield _sse("token", token)
    except Exception:  # noqa: BLE001 - timeout LLM, réseau, etc.
        yield _sse(
            "error",
            {
                "code": "GENERATION_ERROR",
                "message": (
                    "La génération a échoué ou a expiré. "
                    "Veuillez réessayer."
                ),
            },
        )
        return

    yield _sse(
        "done",
        {
            "answer_id": str(uuid.uuid4()),
            "conversation_id": payload.conversation_id or str(uuid.uuid4()),
            "refused": False,
            "disclaimer": DISCLAIMER,
        },
    )
