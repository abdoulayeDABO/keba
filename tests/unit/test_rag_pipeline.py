from __future__ import annotations

from typing import Any, Iterator, Mapping

from rag.pipeline import REFUSAL_MESSAGE, RAGPipeline
from retrieval.retriever import SearchResult


class FakeRetriever:
    def __init__(self, results: list[SearchResult]) -> None:
        self.results = results
        self.calls: list[tuple[str, list[str], Mapping[str, Any] | None]] = []

    def search_with_variants(
        self,
        query: str,
        variants: list[str],
        top_k: int | None = None,
        filters: Mapping[str, Any] | None = None,
    ) -> list[SearchResult]:
        self.calls.append((query, variants, filters))
        return self.results


class FakeLLM:
    def __init__(self, response: str = "", chunks: list[str] | None = None) -> None:
        self.response = response
        self.chunks = chunks or []
        self.complete_calls = 0
        self.stream_calls = 0

    def complete(self, messages: list[dict[str, str]], **kwargs: Any) -> str:
        self.complete_calls += 1
        return self.response

    def stream(self, messages: list[dict[str, str]], **kwargs: Any) -> Iterator[str]:
        self.stream_calls += 1
        yield from self.chunks


class FakeVariants:
    def generate(self, query: str, *, budget_ms: float | None = None) -> list[str]:
        return [query, f"{query} variante"]


def _result() -> SearchResult:
    return SearchResult(
        "c1",
        1.0,
        {
            "code": "Code du travail",
            "article": "L.1",
            "text": "Le préavis est de trois mois.",
            "url": "http://example.test",
            "context_prefix": "Code du travail, article L.1",
            "pdf_page_start": 12,
        },
    )


def test_pipeline_refuses_without_sources() -> None:
    llm = FakeLLM()
    pipeline = RAGPipeline(FakeRetriever([]), llm)  # type: ignore[arg-type]

    outcome = pipeline.answer("Quel est le préavis ?")

    assert outcome.refused
    assert outcome.answer == REFUSAL_MESSAGE
    assert outcome.sources == []
    assert llm.complete_calls == 0


def test_pipeline_returns_cited_answer() -> None:
    llm = FakeLLM("Le préavis est de trois mois [1].")
    pipeline = RAGPipeline(FakeRetriever([_result()]), llm)  # type: ignore[arg-type]

    outcome = pipeline.answer(
        "Quel est le préavis ?",
        history=[{"role": "user", "content": "Bonjour"}],
        technical=True,
    )

    assert not outcome.refused
    assert outcome.answer == "Le préavis est de trois mois [1]."
    assert outcome.citation_check is not None
    assert outcome.citation_check.valid == {1}
    assert outcome.sources[0].citation == "Code du travail, article L.1"
    assert outcome.sources[0].page == 12
    assert llm.complete_calls == 1


def test_pipeline_refuses_invalid_citation() -> None:
    llm = FakeLLM("Réponse fondée sur [2].")
    pipeline = RAGPipeline(FakeRetriever([_result()]), llm)  # type: ignore[arg-type]

    outcome = pipeline.answer("Quel est le préavis ?")

    assert outcome.refused
    assert outcome.answer == REFUSAL_MESSAGE
    assert outcome.citation_check is not None
    assert outcome.citation_check.invalid == {2}


def test_pipeline_uses_query_variants() -> None:
    retriever = FakeRetriever([_result()])
    pipeline = RAGPipeline(
        retriever,  # type: ignore[arg-type]
        FakeLLM("Le préavis est de trois mois [1]."),  # type: ignore[arg-type]
        variant_generator=FakeVariants(),  # type: ignore[arg-type]
    )

    outcome = pipeline.answer("Quel est le préavis ?")

    assert outcome.variants == ["Quel est le préavis ?", "Quel est le préavis ? variante"]
    assert retriever.calls[0][1] == outcome.variants


def test_pipeline_streams_answer() -> None:
    llm = FakeLLM(chunks=["La ", "réponse [1]."])
    pipeline = RAGPipeline(FakeRetriever([_result()]), llm)  # type: ignore[arg-type]

    assert list(pipeline.stream("Quel est le préavis ?")) == ["La ", "réponse [1]."]
    assert llm.stream_calls == 1


def test_pipeline_streams_refusal() -> None:
    pipeline = RAGPipeline(FakeRetriever([]), FakeLLM())  # type: ignore[arg-type]

    assert list(pipeline.stream("Quel est le préavis ?")) == [REFUSAL_MESSAGE]
