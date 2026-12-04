"""Route de santé."""

from __future__ import annotations

from fastapi import APIRouter, Request

from api.schemas import Health

router = APIRouter(tags=["health"])


@router.get("/health", response_model=Health)
def health(request: Request) -> Health:
    pipeline = getattr(request.app.state, "pipeline", None)
    manifest = getattr(request.app.state, "index_manifest", None)
    status = "ok" if pipeline is not None else "degraded"
    components = {
        "vector_store": "ok" if pipeline is not None else "down",
        "llm": "ok" if pipeline is not None else "down",
        "embeddings": "ok" if pipeline is not None else "down",
    }
    index = {}
    if manifest is not None:
        index = {
            "embedding_model": manifest.embedding_model,
            "documents": manifest.documents,
            "chunks": manifest.chunks,
        }
    return Health(status=status, components=components, index=index)
