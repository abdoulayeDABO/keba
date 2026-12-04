from __future__ import annotations

from typing import Any, Mapping

from retrieval.bm25_retriever import BM25Retriever
from retrieval.dense_retriever import DenseRetriever
from retrieval.filters import apply_filters, matches
from retrieval.hybrid_retriever import HybridRetriever, RetrieverConfig
from retrieval.latency import LatencyBudget
from retrieval.parent_resolver import ParentResolver
from retrieval.query_variants import QueryVariantGenerator
from retrieval.retriever import SearchResult
from retrieval.synonyms import expand_query


class FakeRetriever:
    def __init__(self, results: dict[str, list[SearchResult]]) -> None:
        self.results = results

    def search(
        self,
        query: str,
        top_k: int = 5,
        filters: Mapping[str, Any] | None = None,
    ) -> list[SearchResult]:
        return apply_filters(self.results.get(query, []), filters)


class FakeEmbedder:
    def embed_query(self, text: str) -> list[float]:
        return [float(len(text))]


class FakeStore:
    def __init__(self, results: list[SearchResult]) -> None:
        self.results = results
        self.filters: Mapping[str, Any] | None = None

    def search(
        self,
        vector: list[float],
        top_k: int = 5,
        filters: Mapping[str, Any] | None = None,
    ) -> list[SearchResult]:
        self.filters = filters
        return self.results[:top_k]


class FakeBM25:
    def __init__(self, results: list[SearchResult]) -> None:
        self.results = results

    def search(self, query: str, top_k: int = 5) -> list[SearchResult]:
        return self.results[:top_k]


class FakeLLM:
    def __init__(self, response: str = "", *, error: bool = False) -> None:
        self.response = response
        self.error = error

    def complete(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float | None = None,
    ) -> str:
        if self.error:
            raise RuntimeError("LLM indisponible")
        return self.response


def _config(**overrides: Any) -> RetrieverConfig:
    values: dict[str, Any] = {
        "dense_top_k": 5,
        "bm25_top_k": 5,
        "rrf_k": 60,
        "dense_weight": 0.6,
        "bm25_weight": 0.4,
        "final_top_n": 10,
        "min_score": 0.0,
        "parent_document": False,
    }
    values.update(overrides)
    return RetrieverConfig(**values)


def test_synonyms_expand_acronyms() -> None:
    assert expand_query("CDT") == "CDT (Code du travail)"
    assert "Code des obligations" in expand_query("COCC et CDT")
    assert expand_query("code du travail") == "code du travail"


def test_filters() -> None:
    payload = {"code": "CDT", "status": "final"}
    assert matches(payload, {"code": "CDT"})
    assert matches(payload, {"code": ["CDT", "CP"]})
    assert not matches(payload, {"code": "CP"})
    assert apply_filters(
        [
            SearchResult("a", 1.0, payload),
            SearchResult("b", 1.0, {"code": "CP"}),
        ],
        {"code": "CDT"},
    )[0].chunk_id == "a"


def test_dense_retriever() -> None:
    store = FakeStore(
        [
            SearchResult("a", 0.9, {"code": "CDT"}),
            SearchResult("b", 0.8, {"code": "CP"}),
        ]
    )
    retriever = DenseRetriever(FakeEmbedder(), store)  # type: ignore[arg-type]

    results = retriever.search("contrat", top_k=2, filters={"code": "CDT"})

    assert [result.chunk_id for result in results] == ["a"]
    assert store.filters == {"code": "CDT"}


def test_bm25_retriever() -> None:
    retriever = BM25Retriever(  # type: ignore[arg-type]
        FakeBM25(
            [
                SearchResult("a", 2.0, {"code": "CDT"}),
                SearchResult("b", 1.0, {"code": "CP"}),
            ]
        )
    )

    results = retriever.search("contrat", top_k=2, filters={"code": "CDT"})

    assert [result.chunk_id for result in results] == ["a"]


def test_query_variants() -> None:
    generator = QueryVariantGenerator(
        FakeLLM("Comment calculer ?\nQuelles règles ?\n- Le calcul"),  # type: ignore[arg-type]
        max_variants=4,
    )

    variants = generator.generate("Calcul du préavis")

    assert variants[0] == "Calcul du préavis"
    assert len(variants) == 4
    assert len(set(variants)) == 4


def test_query_variants_fallback() -> None:
    generator = QueryVariantGenerator(FakeLLM(error=True), max_variants=4)  # type: ignore[arg-type]

    assert generator.generate("Calcul du préavis") == ["Calcul du préavis"]
    assert generator.generate("   ") == []


def test_query_variants_latency_budget() -> None:
    generator = QueryVariantGenerator(
        FakeLLM("Une variante"),  # type: ignore[arg-type]
        max_variants=4,
    )

    assert generator.generate("Calcul du préavis", budget_ms=0) == [
        "Calcul du préavis"
    ]


def test_latency_budget() -> None:
    budget = LatencyBudget(0)
    assert budget.expired()
    assert budget.remaining_ms() == 0.0


def test_hybrid_retriever_fuses_rankings() -> None:
    dense = FakeRetriever(
        {
            "q": [
                SearchResult("a", 0.9, {"parent_id": "p1"}),
                SearchResult("b", 0.8, {"parent_id": "p2"}),
            ]
        }
    )
    bm25 = FakeRetriever(
        {
            "q": [
                SearchResult("b", 2.0, {"parent_id": "p2"}),
                SearchResult("c", 1.0, {"parent_id": "p3"}),
            ]
        }
    )
    retriever = HybridRetriever(dense, bm25, _config(), expand_queries=False)

    results = retriever.search("q")

    assert [result.chunk_id for result in results] == ["b", "a", "c"]


def test_hybrid_retriever_deduplicates_by_parent() -> None:
    dense = FakeRetriever(
        {
            "q": [
                SearchResult("a", 0.9, {"parent_id": "p1"}),
                SearchResult("b", 0.8, {"parent_id": "p1"}),
            ]
        }
    )
    bm25 = FakeRetriever({"q": []})
    retriever = HybridRetriever(
        dense,
        bm25,
        _config(parent_document=True),
        expand_queries=False,
    )

    results = retriever.search("q")

    assert [result.chunk_id for result in results] == ["a"]


def test_hybrid_retriever_applies_dense_threshold() -> None:
    dense = FakeRetriever(
        {
            "q": [
                SearchResult("faible", 0.4, {"parent_id": "p1"}),
                SearchResult("fort", 0.9, {"parent_id": "p2"}),
            ]
        }
    )
    retriever = HybridRetriever(
        dense,
        FakeRetriever({"q": []}),
        _config(min_score=0.5),
        expand_queries=False,
    )

    results = retriever.search("q")

    assert [result.chunk_id for result in results] == ["fort"]


def test_hybrid_retriever_refusal_signal() -> None:
    retriever = HybridRetriever(
        FakeRetriever({"q": []}),
        FakeRetriever({"q": []}),
        _config(),
        expand_queries=False,
    )

    outcome = retriever.search_with_status("q")

    assert outcome.refused
    assert outcome.results == []


def test_parent_resolver() -> None:
    resolver = ParentResolver.from_chunks(
        [
            {"parent_id": "p1", "chunk_index": 0, "text": "alinéa 1", "code": "CDT"},
            {"parent_id": "p1", "chunk_index": 1, "text": "alinéa 2", "code": "CDT"},
        ]
    )

    results = resolver.resolve([SearchResult("c1", 0.5, {"parent_id": "p1"})])

    assert results[0].chunk_id == "p1"
    assert results[0].payload["text"] == "alinéa 1\nalinéa 2"
    assert results[0].payload["code"] == "CDT"
