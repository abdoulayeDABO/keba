"""Reranking via l'API Cohere."""

from __future__ import annotations

import os

from reranking.base_reranker import BaseReranker
from retrieval.retriever import SearchResult


class CohereReranker(BaseReranker):
    """Reranker qui réordonne les résultats via l'API Cohere."""

    def __init__(
        self,
        model: str = "rerank-multilingual-v3.0",
        *,
        api_key: str | None = None,
    ) -> None:
        """Initialise le reranker et valide la présence de la clé API."""
        self._model = model
        self._api_key = api_key or os.getenv("COHERE_API_KEY")
        if not self._api_key:
            raise ValueError("COHERE_API_KEY est requis pour CohereReranker.")

    def _client(self) -> object:
        """Crée et retourne un client Cohere, en important le paquet à la demande."""
        try:
            import cohere
        except ImportError as exc:
            raise RuntimeError("Le paquet 'cohere' est requis : pip install cohere") from exc
        return cohere.Client(api_key=self._api_key)

    def rerank(
        self,
        query: str,
        results: list[SearchResult],
        top_n: int = 5,
    ) -> list[SearchResult]:
        """Réordonne les résultats par pertinence Cohere et conserve `top_n` éléments."""
        if not results:
            return []
        documents = [result.payload.get("text", "") for result in results]
        response = self._client().rerank(  # type: ignore[attr-defined]
            model=self._model,
            query=query,
            documents=documents,
            top_n=min(top_n, len(results)),
        )
        reranked: list[SearchResult] = []
        for item in response.results:
            original = results[item.index]
            reranked.append(
                SearchResult(
                    chunk_id=original.chunk_id,
                    score=float(item.relevance_score),
                    payload=original.payload,
                )
            )
        return reranked
