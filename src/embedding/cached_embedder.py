"""Décorateur de cache pour les modèles d'embedding."""

from __future__ import annotations

from embedding.base_embedder import BaseEmbedder
from embedding.embedding_cache import EmbeddingCache


class CachedEmbedder(BaseEmbedder):
    def __init__(self, embedder: BaseEmbedder, cache: EmbeddingCache) -> None:
        self._embedder = embedder
        self._cache = cache

    @property
    def model_name(self) -> str:
        return self._embedder.model_name

    @property
    def dimension(self) -> int:
        return self._embedder.dimension

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []

        model = self._embedder.model_name
        results: list[list[float] | None] = [None] * len(texts)
        missing: list[int] = []
        for index, text in enumerate(texts):
            cached = self._cache.get(model, text)
            if cached is None:
                missing.append(index)
            else:
                results[index] = cached

        if missing:
            fresh = self._embedder.embed_documents([texts[index] for index in missing])
            for index, vector in zip(missing, fresh, strict=True):
                results[index] = vector
                self._cache.put(model, texts[index], vector)

        return [vector for vector in results if vector is not None]

    def embed_query(self, text: str) -> list[float]:
        model = self._embedder.model_name
        cached = self._cache.get(model, text)
        if cached is not None:
            return cached

        vector = self._embedder.embed_query(text)
        self._cache.put(model, text, vector)
        return vector
