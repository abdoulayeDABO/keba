from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

import yaml
from fastapi.testclient import TestClient

from api.app import create_app
from api.rate_limit import RateLimiter
from api.schemas import EvalReport, EvalRequest, IngestReport
from generation.citation_checker import check_citations
from generation.prompt_builder import Source
from rag.pipeline import DISCLAIMER, PreparedRAG, RAGAnswer


class FakePipeline:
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
    def run(self, *, force: bool = False, documents: list[str] | None = None) -> IngestReport:
        now = datetime.now(timezone.utc)
        return IngestReport(
            started_at=now,
            finished_at=now,
            documents_processed=6,
            articles=3230,
            chunks=3250,
        )


class FakeEvalService:
    def run(self, request: EvalRequest) -> EvalReport:
        return EvalReport(
            run_id="run-1",
            created_at=datetime.now(timezone.utc),
            hit_at_k={"1": 1.0},
            mrr=1.0,
            ndcg_at_k={"1": 1.0},
        )


def _client(**overrides: Any) -> TestClient:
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
    client = _client()

    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    codes = client.get("/api/v1/codes")
    assert codes.status_code == 200
    assert len(codes.json()) == 6


def test_query_json_and_filters() -> None:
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
    assert pipeline.filters == {"code": ["code-du-travail"], "status": "projet"}


def test_query_sse() -> None:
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
    client = _client()

    response = client.post("/api/v1/query", json={"question": "ab"})

    assert response.status_code == 400
    assert response.json()["code"] == "BAD_REQUEST"


def test_rate_limit() -> None:
    client = _client(rate_limiter=RateLimiter(limit=1))

    first = client.post("/api/v1/query", json={"question": "Question ?", "stream": False})
    second = client.post("/api/v1/query", json={"question": "Question ?", "stream": False})

    assert first.status_code == 200
    assert second.status_code == 429


def test_feedback() -> None:
    client = _client()

    response = client.post(
        "/api/v1/feedback",
        json={"answer_id": "answer-1", "rating": "up", "comment": "clair"},
    )

    assert response.status_code == 201
    assert response.json()["rating"] == "up"


def test_openapi_contract_paths_and_schemas() -> None:
    contract_path = (
        Path(__file__).resolve().parents[2]
        / "specs"
        / "001-assistant-juridique-sn"
        / "contracts"
        / "openapi.yaml"
    )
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
