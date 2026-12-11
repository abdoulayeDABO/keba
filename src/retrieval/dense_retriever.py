"""Recherche dense au-dessus d'un magasin vectoriel."""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from embedding.base_embedder import BaseEmbedder
from retrieval.filters import apply_filters
from retrieval.retriever import SearchResult

if TYPE_CHECKING:
    from indexing.base_store import VectorStore


class DenseRetriever:
    """Retriever sémantique basé sur les embeddings et un magasin vectoriel."""

    def __init__(self, embedder: BaseEmbedder, store: VectorStore) -> None:
        """Initialise le retriever avec l'embedder et le magasin vectoriel fournis."""
        self._embedder = embedder
        self._store = store

    def search(
        self,
        query: str,
        top_k: int = 5,
        filters: Mapping[str, Any] | None = None,
    ) -> list[SearchResult]:
        """Recherche les chunks sémantiquement proches et applique les filtres."""
        vector = self._embedder.embed_query(query)
        results = self._store.search(vector, top_k=top_k, filters=filters)
        return apply_filters(results, filters)
