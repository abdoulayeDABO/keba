"""Embeddings locaux via fastembed (modèle BGE-M3 par défaut)."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from embedding.base_embedder import BaseEmbedder

DEFAULT_MODEL = "BAAI/bge-m3"


class LocalEmbedder(BaseEmbedder):
    def __init__(
        self,
        model_name: str = DEFAULT_MODEL,
        *,
        query_prefix: str = "",
        document_prefix: str = "",
        cache_dir: str | Path | None = None,
        threads: int | None = None,
    ) -> None:
        self._model_name = model_name
        self._query_prefix = query_prefix
        self._document_prefix = document_prefix
        self._cache_dir = cache_dir
        self._threads = threads
        self._model: Any | None = None
        self._dimension: int | None = None

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def dimension(self) -> int:
        if self._dimension is None:
            vector = next(iter(self._load().embed(["dimension"])))
            self._dimension = len(vector)
        return self._dimension

    def _load(self) -> Any:
        if self._model is None:
            try:
                from fastembed import TextEmbedding
            except ImportError as exc:
                raise RuntimeError(
                    "Le paquet 'fastembed' est requis : pip install fastembed"
                ) from exc

            options: dict[str, Any] = {"model_name": self._model_name}
            if self._cache_dir is not None:
                options["cache_dir"] = str(self._cache_dir)
            if self._threads is not None:
                options["threads"] = self._threads
            self._model = TextEmbedding(**options)
        return self._model

    @staticmethod
    def _normalize(vector: list[float]) -> list[float]:
        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0:
            return list(vector)
        return [value / norm for value in vector]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        prepared = [f"{self._document_prefix}{text}" for text in texts]
        vectors = self._load().embed(prepared)
        return [
            self._normalize([float(value) for value in vector]) for vector in vectors
        ]

    def embed_query(self, text: str) -> list[float]:
        vector = next(iter(self._load().embed([f"{self._query_prefix}{text}"])))
        return self._normalize([float(value) for value in vector])
