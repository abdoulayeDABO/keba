"""Orchestration RAG : variantes → retrieval → génération → vérification."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any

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
    """Résultat de la préparation d'une requête RAG avant génération."""

    question: str
    variants: list[str]
    results: list[SearchResult]
    sources: list[Source]
    prompt: str | None
    refused: bool


@dataclass(frozen=True, slots=True)
class RAGAnswer:
    """Réponse finale du pipeline RAG avec ses sources et sa vérification de citations."""

    answer: str
    sources: list[Source]
    refused: bool
    citation_check: CitationCheck | None = None
    variants: list[str] = field(default_factory=list)


class RAGPipeline:
    """Orchestre la génération de variantes, le retrieval, la génération et la vérification."""

    def __init__(
        self,
        retriever: HybridRetriever,
        llm: LLMClient | None = None,
        *,
        chat_model: Any | None = None,
        variant_generator: QueryVariantGenerator | None = None,
        max_sources: int = 10,
        budget_ms: float | None = None,
    ) -> None:
        """Initialise le pipeline avec son retriever, son LLM LangChain ou client brut."""
        if llm is None and chat_model is None:
            raise ValueError("Un client LLM ou un modèle LangChain est requis.")
        self._retriever = retriever
        self._llm = llm
        self._variant_generator = variant_generator
        self._max_sources = max_sources
        self._budget_ms = budget_ms
        self._chain = self._build_chain(chat_model)
        self.retrieval_mode = "custom"

    @staticmethod
    def _build_chain(chat_model: Any | None) -> Any | None:
        """Construit la chaîne LangChain prompt → modèle → texte, si un modèle est fourni."""
        if chat_model is None:
            return None
        from langchain_core.output_parsers import StrOutputParser
        from langchain_core.prompts import ChatPromptTemplate

        prompt = ChatPromptTemplate.from_messages([("human", "{prompt}")])
        return prompt | chat_model | StrOutputParser()

    def _generate(self, prompt: str) -> str:
        """Génère une réponse complète via LangChain ou le client LLM historique."""
        if self._chain is not None:
            return str(self._chain.invoke({"prompt": prompt}))
        assert self._llm is not None
        return self._llm.complete([{"role": "user", "content": prompt}])

    def _generate_stream(self, prompt: str) -> Iterator[str]:
        """Diffuse une réponse via LangChain ou le client LLM historique."""
        if self._chain is not None:
            yield from self._chain.stream({"prompt": prompt})
            return
        assert self._llm is not None
        yield from self._llm.stream([{"role": "user", "content": prompt}])

    def _variants(self, question: str) -> list[str]:
        """Génère les variantes de la question, ou retourne la question seule par défaut."""
        if self._variant_generator is None:
            return [question]
        variants = self._variant_generator.generate(question, budget_ms=self._budget_ms)
        return variants or [question]

    @staticmethod
    def _sources(results: list[SearchResult]) -> list[Source]:
        """Convertit les résultats de recherche en sources prêtes pour le prompt."""
        sources: list[Source] = []
        for result in results:
            payload = result.payload
            metadata = payload.get("metadata")
            meta = metadata if isinstance(metadata, Mapping) else {}
            code = str(
                payload.get("code")
                or meta.get("code")
                or payload.get("source")
                or meta.get("source")
                or "Code"
            )
            article = str(payload.get("article") or meta.get("article") or "")
            citation = str(
                payload.get("context_prefix")
                or (f"{code}, article {article}" if article else code)
            )
            page = payload.get("pdf_page_start") or meta.get("pdf_page_start")
            statut = (
                payload.get("status")
                or payload.get("statut")
                or meta.get("status")
                or meta.get("statut")
            )
            url = payload.get("url") or meta.get("url")
            sources.append(
                Source(
                    citation=citation,
                    text=str(payload.get("text") or ""),
                    url=str(url) if url else None,
                    code=code,
                    article=article or None,
                    page=int(page) if isinstance(page, (int, float)) else None,
                    statut=str(statut) if statut else None,
                )
            )
        return sources

    def _retrieve(
        self,
        question: str,
        variants: list[str],
        filters: Mapping[str, Any] | None,
    ) -> list[SearchResult]:
        """Recherche les passages pertinents pour la question et ses variantes."""
        if hasattr(self._retriever, "search_with_variants"):
            return self._retriever.search_with_variants(
                question,
                variants,
                top_k=self._max_sources,
                filters=filters,
            )

        results: list[SearchResult] = []
        seen: set[str] = set()
        for query in [question, *variants]:
            for result in self._retriever.search(
                query,
                top_k=self._max_sources,
                filters=filters,
            ):
                if result.chunk_id in seen:
                    continue
                seen.add(result.chunk_id)
                results.append(result)
                if len(results) >= self._max_sources:
                    return results
        return results

    def prepare(
        self,
        question: str,
        *,
        history: list[dict[str, str]] | None = None,
        technical: bool = False,
        filters: Mapping[str, Any] | None = None,
    ) -> PreparedRAG:
        """Prépare la requête : variantes, retrieval, sources et prompt, ou refus."""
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
        """Génère une réponse complète et la refuse si les citations sont invalides."""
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

        raw = self._generate(prepared.prompt)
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
        """Diffuse la réponse à partir d'une requête déjà préparée, ou le refus."""
        if prepared.refused or prepared.prompt is None:
            yield REFUSAL_MESSAGE
            return
        yield from self._generate_stream(prepared.prompt)

    def stream(
        self,
        question: str,
        *,
        history: list[dict[str, str]] | None = None,
        technical: bool = False,
        filters: Mapping[str, Any] | None = None,
    ) -> Iterator[str]:
        """Prépare la requête puis diffuse la réponse en streaming."""
        prepared = self.prepare(
            question,
            history=history,
            technical=technical,
            filters=filters,
        )
        yield from self.stream_prepared(prepared)
