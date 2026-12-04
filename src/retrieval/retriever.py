"""Contrat commun des retriever."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Protocol


@dataclass(frozen=True, slots=True)
class SearchResult:
    chunk_id: str
    score: float
    payload: dict[str, Any] = field(default_factory=dict)


class Retriever(Protocol):
    def search(
        self,
        query: str,
        top_k: int = 5,
        filters: Mapping[str, Any] | None = None,
    ) -> list[SearchResult]:
        """Retourne les meilleurs chunks pour une requête."""
