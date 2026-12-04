"""Fusion RRF et déduplication des passages."""

from __future__ import annotations

from retrieval.retriever import SearchResult


def reciprocal_rank_fusion(
    rankings: list[list[str]],
    *,
    k: int = 60,
    weights: list[float] | None = None,
) -> list[tuple[str, float]]:
    """Fusionne des classements par Reciprocal Rank Fusion."""
    if k <= 0:
        raise ValueError("k doit être strictement positif.")
    if weights is not None and len(weights) != len(rankings):
        raise ValueError("weights doit avoir la même taille que rankings.")

    scores: dict[str, float] = {}
    for index, ranking in enumerate(rankings):
        weight = weights[index] if weights is not None else 1.0
        for rank, chunk_id in enumerate(ranking, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + weight / (k + rank)
    return sorted(scores.items(), key=lambda item: item[1], reverse=True)


def deduplicate_results(
    results: list[SearchResult],
    *,
    by_parent: bool = False,
) -> list[SearchResult]:
    """Conserve le meilleur résultat par chunk ou par article parent."""
    seen: set[str] = set()
    deduplicated: list[SearchResult] = []
    for result in results:
        key = result.payload.get("parent_id") if by_parent else None
        key = str(key or result.chunk_id)
        if key in seen:
            continue
        seen.add(key)
        deduplicated.append(result)
    return deduplicated
