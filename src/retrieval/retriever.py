"""Contrat commun des retriever."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True, slots=True)
class SearchResult:
    """Résultat de recherche composé d'un identifiant, d'un score et d'un payload."""

    chunk_id: str
    score: float
    payload: dict[str, Any] = field(default_factory=dict)


class Retriever(Protocol):
    """Contrat commun des retrieveurs de chunks."""

    def search(
        self,
        query: str,
        top_k: int = 5,
        filters: Mapping[str, Any] | None = None,
    ) -> list[SearchResult]:
        """Retourne les meilleurs chunks pour une requête."""
