"""Embeddings locaux via fastembed (modèle multilingue léger par défaut)."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from embedding.base_embedder import BaseEmbedder

# Modèle multilingue léger (384 dims, ~0,22 Go) adapté au français et au droit
# sénégalais. Bien plus économe que `multilingual-e5-large` (2,24 Go) pour un
# déploiement local contraint en mémoire.
DEFAULT_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
E5_QUERY_PREFIX = "query: "
E5_DOCUMENT_PREFIX = "passage: "


class LocalEmbedder(BaseEmbedder):
    """Embedder local basé sur fastembed avec normalisation des vecteurs."""

    def __init__(
        self,
        model_name: str = DEFAULT_MODEL,
        *,
        query_prefix: str = "",
        document_prefix: str = "",
        cache_dir: str | Path | None = None,
        threads: int | None = None,
    ) -> None:
        """Configure le modèle, les préfixes E5 et les options de chargement."""
        self._model_name = model_name
        is_e5 = "multilingual-e5" in model_name or model_name.startswith("e5-")
        self._query_prefix = query_prefix or (E5_QUERY_PREFIX if is_e5 else "")
        self._document_prefix = document_prefix or (
            E5_DOCUMENT_PREFIX if is_e5 else ""
        )
        self._cache_dir = cache_dir
        self._threads = threads
        self._model: Any | None = None
        self._dimension: int | None = None

    @property
    def model_name(self) -> str:
        """Retourne le nom du modèle configuré."""
        return self._model_name

    @property
    def dimension(self) -> int:
        """Retourne la dimension des vecteurs, en la mesurant au besoin."""
        if self._dimension is None:
            vector = next(iter(self._load().embed(["dimension"])))
            self._dimension = len(vector)
        return self._dimension

    def _load(self) -> Any:
        """Charge le modèle fastembed à la demande et le met en cache."""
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
        """Normalise un vecteur à la norme euclidienne unitaire."""
        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0:
            return list(vector)
        return [value / norm for value in vector]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Encode et normalise un lot de passages."""
        if not texts:
            return []
        prepared = [f"{self._document_prefix}{text}" for text in texts]
        vectors = self._load().embed(prepared)
        return [
            self._normalize([float(value) for value in vector]) for vector in vectors
        ]

    def embed_query(self, text: str) -> list[float]:
        """Encode et normalise une requête."""
        vector = next(iter(self._load().embed([f"{self._query_prefix}{text}"])))
        return self._normalize([float(value) for value in vector])
