"""Orchestration RAG : variantes → retrieval → génération → vérification."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterator, Mapping

from generation.citation_checker import CitationCheck, check_citations
from generation.llm_client import LLMClient
from generation.prompt_builder import Source, build_prompt
from retrieval.hybrid_retriever import HybridRetriever
from retrieval.query_variants import QueryVariantGenerator
from retrieval.retriever import SearchResult

REFUSAL_MESSAGE = (
    "Je ne dispose pas de sources suffisantes dans le corpus pour répondre de manière "
    "fiable. Cette réponse est informative et ne remplace pas un avis juridique."
)

DISCLAIMER = "Cette réponse est informative et ne remplace pas un avis juridique."


@dataclass(frozen=True, slots=True)
class PreparedRAG:
    question: str
    variants: list[str]
    results: list[SearchResult]
    sources: list[Source]
    prompt: str | None
    refused: bool


@dataclass(frozen=True, slots=True)
class RAGAnswer:
    answer: str
    sources: list[Source]
    refused: bool
    citation_check: CitationCheck | None = None
    variants: list[str] = field(default_factory=list)


class RAGPipeline:
    def __init__(
        self,
        retriever: HybridRetriever,
        llm: LLMClient,
        *,
        variant_generator: QueryVariantGenerator | None = None,
        max_sources: int = 10,
        budget_ms: float | None = None,
    ) -> None:
        self._retriever = retriever
        self._llm = llm
        self._variant_generator = variant_generator
        self._max_sources = max_sources
        self._budget_ms = budget_ms

    def _variants(self, question: str) -> list[str]:
        if self._variant_generator is None:
            return [question]
        variants = self._variant_generator.generate(question, budget_ms=self._budget_ms)
        return variants or [question]

    @staticmethod
    def _sources(results: list[SearchResult]) -> list[Source]:
        sources: list[Source] = []
        for result in results:
            payload = result.payload
            code = str(payload.get("code") or payload.get("source") or "Code")
            article = str(payload.get("article") or "")
            citation = str(
                payload.get("context_prefix")
                or (f"{code}, article {article}" if article else code)
            )
            page = payload.get("pdf_page_start")
            sources.append(
                Source(
                    citation=citation,
                    text=str(payload.get("text") or ""),
                    url=str(payload["url"]) if payload.get("url") else None,
                    code=code,
                    article=article or None,
                    page=int(page) if isinstance(page, (int, float)) else None,
                )
            )
        return sources

    def _retrieve(
        self,
        question: str,
        variants: list[str],
        filters: Mapping[str, Any] | None,
    ) -> list[SearchResult]:
        return self._retriever.search_with_variants(
            question,
            variants,
            top_k=self._max_sources,
            filters=filters,
        )

    def prepare(
        self,
        question: str,
        *,
        history: list[dict[str, str]] | None = None,
        technical: bool = False,
        filters: Mapping[str, Any] | None = None,
    ) -> PreparedRAG:
        variants = self._variants(question)
        results = self._retrieve(question, variants, filters)
        if not results:
            return PreparedRAG(
                question=question,
                variants=variants,
                results=[],
                sources=[],
                prompt=None,
                refused=True,
            )

        sources = self._sources(results)
        prompt = build_prompt(
            question,
            sources,
            history=history,
            technical=technical,
        )
        return PreparedRAG(
            question=question,
            variants=variants,
            results=results,
            sources=sources,
            prompt=prompt,
            refused=False,
        )

    def answer(
        self,
        question: str,
        *,
        history: list[dict[str, str]] | None = None,
        technical: bool = False,
        filters: Mapping[str, Any] | None = None,
    ) -> RAGAnswer:
        prepared = self.prepare(
            question,
            history=history,
            technical=technical,
            filters=filters,
        )
        if prepared.refused or prepared.prompt is None:
            return RAGAnswer(
                answer=REFUSAL_MESSAGE,
                sources=prepared.sources,
                refused=True,
                variants=prepared.variants,
            )

        raw = self._llm.complete([{"role": "user", "content": prepared.prompt}])
        citation_check = check_citations(raw, len(prepared.sources))
        if not citation_check.is_valid:
            return RAGAnswer(
                answer=REFUSAL_MESSAGE,
                sources=prepared.sources,
                refused=True,
                citation_check=citation_check,
                variants=prepared.variants,
            )
        return RAGAnswer(
            answer=raw,
            sources=prepared.sources,
            refused=False,
            citation_check=citation_check,
            variants=prepared.variants,
        )

    def stream_prepared(self, prepared: PreparedRAG) -> Iterator[str]:
        if prepared.refused or prepared.prompt is None:
            yield REFUSAL_MESSAGE
            return
        yield from self._llm.stream([{"role": "user", "content": prepared.prompt}])

    def stream(
        self,
        question: str,
        *,
        history: list[dict[str, str]] | None = None,
        technical: bool = False,
        filters: Mapping[str, Any] | None = None,
    ) -> Iterator[str]:
        prepared = self.prepare(
            question,
            history=history,
            technical=technical,
            filters=filters,
        )
        yield from self.stream_prepared(prepared)
