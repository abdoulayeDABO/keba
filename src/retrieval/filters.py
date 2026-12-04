"""Filtres de métadonnées appliqués aux résultats."""

from __future__ import annotations

from typing import Any, Mapping

from retrieval.retriever import SearchResult


def matches(payload: Mapping[str, Any], filters: Mapping[str, Any] | None) -> bool:
    if not filters:
        return True
    for key, expected in filters.items():
        actual = payload.get(key)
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
    return [result for result in results if matches(result.payload, filters)]
