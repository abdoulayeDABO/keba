"""Filtres de métadonnées appliqués aux résultats."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from retrieval.retriever import SearchResult


def _field(payload: Mapping[str, Any], key: str) -> Any:
    """Lit un champ à la racine du payload, puis dans ses métadonnées imbriquées."""
    if key in payload:
        return payload[key]
    metadata = payload.get("metadata")
    if isinstance(metadata, Mapping):
        return metadata.get(key)
    return None


def matches(payload: Mapping[str, Any], filters: Mapping[str, Any] | None) -> bool:
    """Indique si un payload satisfait tous les filtres fournis."""
    if not filters:
        return True
    for key, expected in filters.items():
        actual = _field(payload, key)
        if isinstance(expected, (list, tuple, set)):
            if actual not in expected:
                return False
        elif actual != expected:
            return False
    return True


def apply_filters(
    results: list[SearchResult],
    filters: Mapping[str, Any] | None,
) -> list[SearchResult]:
    """Filtre les résultats en ne conservant que ceux dont le payload correspond."""
    return [result for result in results if matches(result.payload, filters)]
