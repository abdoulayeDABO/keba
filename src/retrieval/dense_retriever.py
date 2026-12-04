"""Recherche dense au-dessus d'un magasin vectoriel."""

from __future__ import annotations

from typing import Any, Mapping

from embedding.base_embedder import BaseEmbedder
from indexing.base_store import VectorStore
from retrieval.filters import apply_filters
from retrieval.retriever import SearchResult


class DenseRetriever:
    def __init__(self, embedder: BaseEmbedder, store: VectorStore) -> None:
        self._embedder = embedder
        self._store = store

    def search(
        self,
        query: str,
        top_k: int = 5,
        filters: Mapping[str, Any] | None = None,
    ) -> list[SearchResult]:
        vector = self._embedder.embed_query(query)
        results = self._store.search(vector, top_k=top_k, filters=filters)
        return apply_filters(results, filters)
