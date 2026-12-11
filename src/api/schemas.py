"""Schémas Pydantic de l'API, alignés sur contracts/openapi.yaml."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class Turn(BaseModel):
    """Un tour de conversation du demandeur ou de l'assistant."""
    role: Literal["user", "assistant"]
    content: str = Field(max_length=4000)


class QueryRequest(BaseModel):
    """Paramètres d'une requête de question juridique."""
    question: str = Field(min_length=3, max_length=2000)
    conversation_id: str | None = None
    history: list[Turn] = Field(default_factory=list, max_length=20)
    codes: list[str] = Field(default_factory=list)
    statut: Literal["en_vigueur", "projet", "all"] = "en_vigueur"
    top_n: int = Field(default=10, ge=1, le=20)
    stream: bool = True


class Citation(BaseModel):
    """Référence à un article ou extrait de code cité dans une réponse."""
    chunk_id: str | None = None
    article: str = ""
    code: str = ""
    page: int | None = None
    source_url: str | None = None
    statut: str | None = None
    verified: bool = False
    excerpt: str = ""


class QueryResponse(BaseModel):
    """Réponse complète à une question, avec citations et métadonnées."""
    answer_id: str
    conversation_id: str
    answer: str
    citations: list[Citation] = Field(default_factory=list)
    refused: bool
    disclaimer: str
    latency_ms: int = 0
    model: str | None = None


class FeedbackRequest(BaseModel):
    """Données d'un avis envoyé sur une réponse."""
    answer_id: str
    rating: Literal["up", "down"]
    comment: str | None = Field(default=None, max_length=1000)


class Feedback(BaseModel):
    """Avis enregistré, identifié et horodaté."""
    feedback_id: str
    answer_id: str
    rating: Literal["up", "down"]
    created_at: datetime


class CodeInfo(BaseModel):
    """Informations descriptives sur un code juridique du catalogue."""
    document_id: str
    title: str
    statut: Literal["en_vigueur", "projet"]
    pages: int
    chunks: int
    source_url: str | None = None
    version_date: str | None = None


class Health(BaseModel):
    """État de santé de l'API et de ses composants."""
    status: Literal["ok", "degraded", "down"]
    version: str = "0.1.0"
    components: dict[str, str] = Field(default_factory=dict)
    index: dict[str, Any] = Field(default_factory=dict)


class IngestRequest(BaseModel):
    """Paramètres d'une demande d'ingestion."""
    force: bool = False
    documents: list[str] = Field(default_factory=list)


class IngestReport(BaseModel):
    """Rapport résumant le résultat d'une ingestion."""
    started_at: datetime
    finished_at: datetime
    documents_processed: int
    documents_skipped: int = 0
    articles: int = 0
    chunks: int = 0
    errors: list[dict[str, str]] = Field(default_factory=list)


class EvalRequest(BaseModel):
    """Paramètres d'une demande d'évaluation."""
    dataset: str = "evaluation/dataset.jsonl"
    k: list[int] = Field(default_factory=lambda: [1, 3, 5, 10])


class EvalReport(BaseModel):
    """Rapport contenant les métriques d'une évaluation."""
    run_id: str
    created_at: datetime
    config_snapshot: dict[str, Any] = Field(default_factory=dict)
    hit_at_k: dict[str, float] = Field(default_factory=dict)
    mrr: float = 0.0
    ndcg_at_k: dict[str, float] = Field(default_factory=dict)
    faithfulness: float = 0.0
    answer_relevancy: float = 0.0
    citation_accuracy: float = 0.0
    latency_p50_ms: int = 0
    latency_p95_ms: int = 0
    cost_per_query_eur: float = 0.0
