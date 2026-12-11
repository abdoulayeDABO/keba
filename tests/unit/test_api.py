from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient

from api.app import create_app
from api.rate_limit import RateLimiter
from api.schemas import EvalReport, EvalRequest, IngestReport
from api.services import FeedbackStore
from generation.citation_checker import check_citations
from generation.prompt_builder import Source
from rag.pipeline import DISCLAIMER, PreparedRAG, RAGAnswer


class FakePipeline:
    """Simule le pipeline RAG pour les tests de l'API."""

    def __init__(self) -> None:
        self.filters: dict[str, Any] | None = None
        self.history: list[dict[str, str]] | None = None

    def _source(self) -> Source:
        return Source(
            citation="Code du travail, article L.1",
            text="Le préavis est de trois mois.",
            url="http://example.test",
            code="Code du travail",
            article="L.1",
            page=12,
        )

    def answer(
        self,
        question: str,
        *,
        history: list[dict[str, str]] | None = None,
        technical: bool = False,
        filters: dict[str, Any] | None = None,
    ) -> RAGAnswer:
        self.filters = filters
        self.history = history
        return RAGAnswer(
            answer="Le préavis est de trois mois [1].",
            sources=[self._source()],
            refused=False,
            citation_check=check_citations("[1]", 1),
            variants=[question],
        )

    def prepare(
        self,
        question: str,
        *,
        history: list[dict[str, str]] | None = None,
        technical: bool = False,
        filters: dict[str, Any] | None = None,
    ) -> PreparedRAG:
        self.filters = filters
        return PreparedRAG(
            question=question,
            variants=[question],
            results=[],
            sources=[self._source()],
            prompt="prompt",
            refused=False,
        )

    def stream_prepared(self, prepared: PreparedRAG) -> Iterator[str]:
        yield "Le "
        yield "préavis [1]."


class FakeIngestService:
    """Simule le service d'ingestion pour les tests de l'API."""

    def run(self, *, force: bool = False, documents: list[str] | None = None) -> IngestReport:
        now = datetime.now(UTC)
        return IngestReport(
            started_at=now,
            finished_at=now,
            documents_processed=6,
            articles=3230,
            chunks=3250,
        )


class FakeEvalService:
    """Simule le service d'évaluation pour les tests de l'API."""

    def run(self, request: EvalRequest) -> EvalReport:
        return EvalReport(
            run_id="run-1",
            created_at=datetime.now(UTC),
            hit_at_k={"1": 1.0},
            mrr=1.0,
            ndcg_at_k={"1": 1.0},
        )


def _client(**overrides: Any) -> TestClient:
    """Construit un client de test avec des services factices surchargéables."""
    options: dict[str, Any] = {
        "pipeline": FakePipeline(),
        "admin_key": "secret",
        "ingest_service": FakeIngestService(),
        "eval_service": FakeEvalService(),
        "rate_limiter": RateLimiter(limit=100),
    }
    options.update(overrides)
    return TestClient(create_app(**options))


def test_health_and_codes() -> None:
    """Vérifie les endpoints de santé et de liste des codes."""
    client = _client()

    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    codes = client.get("/api/v1/codes")
    assert codes.status_code == 200
    assert len(codes.json()) == 6


def test_query_json_and_filters() -> None:
    """Vérifie la réponse JSON de la requête et la transmission des filtres."""
    pipeline = FakePipeline()
    client = _client(pipeline=pipeline)

    response = client.post(
        "/api/v1/query",
        json={
            "question": "Quel est le préavis ?",
            "stream": False,
            "codes": ["code-du-travail"],
            "statut": "projet",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["answer"] == "Le préavis est de trois mois [1]."
    assert payload["citations"][0]["verified"] is True
    assert payload["disclaimer"] == DISCLAIMER
    assert pipeline.filters == {"code": ["codedutravail", "code-du-travail"], "status": "projet"}


def test_query_sse() -> None:
    """Vérifie le flux SSE de la requête avec citations et jetons."""
    client = _client()

    response = client.post(
        "/api/v1/query",
        json={"question": "Quel est le préavis ?", "stream": True},
        headers={"Accept": "text/event-stream"},
    )

    assert response.status_code == 200
    assert '"type": "citation"' in response.text
    assert '"type": "token"' in response.text
    assert '"type": "done"' in response.text


def test_query_validation_error() -> None:
    """Vérifie le renvoi d'une erreur 400 pour une requête invalide."""
    client = _client()

    response = client.post("/api/v1/query", json={"question": "ab"})

    assert response.status_code == 400
    assert response.json()["code"] == "BAD_REQUEST"


def test_rate_limit() -> None:
    """Vérifie le blocage des requêtes au-delà de la limite de débit."""
    client = _client(rate_limiter=RateLimiter(limit=1))

    first = client.post("/api/v1/query", json={"question": "Question ?", "stream": False})
    second = client.post("/api/v1/query", json={"question": "Question ?", "stream": False})

    assert first.status_code == 200
    assert second.status_code == 429


def test_feedback_records_and_persists_rating(tmp_path: Path) -> None:
    """Vérifie l'enregistrement d'un avis et sa persistance sur disque."""
    db_path = tmp_path / "feedback.db"
    store = FeedbackStore(db_path)
    client = _client(feedback_store=store)

    response = client.post(
        "/api/v1/feedback",
        json={"answer_id": "answer-1", "rating": "up", "comment": "clair"},
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["rating"] == "up"
    assert payload["answer_id"] == "answer-1"
    assert payload["feedback_id"]
    assert payload["created_at"]

    stored = store.all()
    assert len(stored) == 1
    assert stored[0].rating == "up"

    reopened = FeedbackStore(db_path)
    assert [item.answer_id for item in reopened.all()] == ["answer-1"]


def test_feedback_accepts_down_without_comment(tmp_path: Path) -> None:
    """Vérifie qu'un avis négatif sans commentaire est accepté."""
    client = _client(feedback_store=FeedbackStore(tmp_path / "feedback.db"))

    response = client.post(
        "/api/v1/feedback",
        json={"answer_id": "answer-2", "rating": "down"},
    )

    assert response.status_code == 201
    assert response.json()["rating"] == "down"


def test_feedback_rejects_invalid_payload(tmp_path: Path) -> None:
    """Vérifie le rejet d'une note inconnue ou d'un answer_id manquant."""
    client = _client(feedback_store=FeedbackStore(tmp_path / "feedback.db"))

    invalid_rating = client.post(
        "/api/v1/feedback",
        json={"answer_id": "answer-1", "rating": "maybe"},
    )
    missing_answer = client.post(
        "/api/v1/feedback",
        json={"rating": "up"},
    )

    assert invalid_rating.status_code == 400
    assert invalid_rating.json()["code"] == "BAD_REQUEST"
    assert missing_answer.status_code == 400


def test_openapi_contract_paths_and_schemas() -> None:
    """Vérifie la conformité du schéma OpenAPI au contrat spécifié."""
    contract_path = (
        Path(__file__).resolve().parents[2]
        / "specs"
        / "001-assistant-juridique-sn"
        / "contracts"
        / "openapi.yaml"
    )
    if not contract_path.exists():
        pytest.skip("Contrat OpenAPI absent (specs/ non versionné).")
    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    schema = _client().get("/openapi.json").json()

    assert set(contract["paths"]) <= set(schema["paths"])
    for name in (
        "QueryRequest",
        "QueryResponse",
        "Citation",
        "FeedbackRequest",
        "CodeInfo",
        "Health",
        "IngestReport",
        "EvalReport",
    ):
        assert name in schema["components"]["schemas"]


def test_admin_endpoints_require_key() -> None:
    """Vérifie que les endpoints d'administration exigent une clé valide."""
    client = _client()

    unauthorized = client.post("/api/v1/ingest", json={})
    assert unauthorized.status_code == 401

    ingest = client.post(
        "/api/v1/ingest",
        json={"force": True},
        headers={"X-Admin-Key": "secret"},
    )
    assert ingest.status_code == 200
    assert ingest.json()["documents_processed"] == 6

    evaluation = client.post(
        "/api/v1/eval",
        json={"k": [1, 3]},
        headers={"X-Admin-Key": "secret"},
    )
    assert evaluation.status_code == 200
    assert evaluation.json()["mrr"] == 1.0
