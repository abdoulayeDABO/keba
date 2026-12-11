"""Recherche lexicale BM25."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from indexing.bm25_index import BM25Index
from retrieval.filters import apply_filters
from retrieval.retriever import SearchResult


class BM25Retriever:
    """Retriever lexical basé sur un index BM25."""

    def __init__(self, index: BM25Index) -> None:
        """Initialise le retriever avec l'index BM25 fourni."""
        self._index = index

    def search(
        self,
        query: str,
        top_k: int = 5,
        filters: Mapping[str, Any] | None = None,
    ) -> list[SearchResult]:
        """Recherche les chunks lexicalement pertinents et applique les filtres."""
        results = self._index.search(query, top_k=top_k)
        return apply_filters(results, filters)
