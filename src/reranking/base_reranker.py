"""Interface commune des rerankers."""

from __future__ import annotations

from abc import ABC, abstractmethod

from retrieval.retriever import SearchResult


class BaseReranker(ABC):
    """Interface commune des rerankers de résultats."""

    @abstractmethod
    def rerank(
        self,
        query: str,
        results: list[SearchResult],
        top_n: int = 5,
    ) -> list[SearchResult]:
        """Réordonne les résultats et conserve les `top_n` meilleurs."""
