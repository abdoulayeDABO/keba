"""Recherche lexicale BM25."""

from __future__ import annotations

from typing import Any, Mapping

from indexing.bm25_index import BM25Index
from retrieval.filters import apply_filters
from retrieval.retriever import SearchResult


class BM25Retriever:
    def __init__(self, index: BM25Index) -> None:
        self._index = index

    def search(
        self,
        query: str,
        top_k: int = 5,
        filters: Mapping[str, Any] | None = None,
    ) -> list[SearchResult]:
        results = self._index.search(query, top_k=top_k)
        return apply_filters(results, filters)
