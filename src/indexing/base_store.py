"""Contrat commun des magasins vectoriels."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from retrieval.retriever import SearchResult


@dataclass(frozen=True, slots=True)
class VectorRecord:
    """Enregistrement d'un vecteur avec son identifiant et ses métadonnées."""

    chunk_id: str
    vector: list[float]
    payload: dict[str, Any] = field(default_factory=dict)
    sparse: dict[int, float] | None = None


@dataclass(frozen=True, slots=True)
class StoreStats:
    """Statistiques d'un magasin vectoriel."""

    count: int
    name: str = ""
    dimension: int | None = None


class VectorStore(ABC):
    """Contrat abstrait commun aux magasins vectoriels."""

    @abstractmethod
    def upsert(self, records: list[VectorRecord]) -> int:
        """Insère ou remplace des vecteurs."""

    @abstractmethod
    def search(
        self,
        vector: list[float],
        top_k: int = 5,
        filters: Mapping[str, Any] | None = None,
    ) -> list[SearchResult]:
        """Recherche les vecteurs les plus proches."""

    @abstractmethod
    def delete(self, chunk_ids: list[str]) -> int:
        """Supprime des chunks par identifiant."""

    @abstractmethod
    def stats(self) -> StoreStats:
        """Retourne le nombre de vecteurs indexés."""
