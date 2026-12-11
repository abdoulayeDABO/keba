"""Métriques de retrieval : Hit@k, MRR, NDCG@k."""

from __future__ import annotations

import math
from collections.abc import Iterable


def hit_at_k(relevant: Iterable[str], retrieved: list[str], k: int) -> float:
    """Retourne 1 si au moins un document pertinent figure dans le top k, sinon 0."""
    relevant_set = set(relevant)
    return 1.0 if any(doc in relevant_set for doc in retrieved[:k]) else 0.0


def reciprocal_rank(relevant: Iterable[str], retrieved: list[str]) -> float:
    """Retourne l'inverse du rang du premier document pertinent trouvé."""
    relevant_set = set(relevant)
    for rank, doc in enumerate(retrieved, start=1):
        if doc in relevant_set:
            return 1.0 / rank
    return 0.0


def ndcg_at_k(relevant: Iterable[str], retrieved: list[str], k: int) -> float:
    """Calcule le NDCG@k de la liste récupérée par rapport aux documents pertinents."""
    relevant_set = set(relevant)
    if not relevant_set or k <= 0:
        return 0.0
    dcg = sum(
        1.0 / math.log2(rank + 1)
        for rank, doc in enumerate(retrieved[:k], start=1)
        if doc in relevant_set
    )
    ideal_hits = min(len(relevant_set), k)
    idcg = sum(1.0 / math.log2(rank + 1) for rank in range(1, ideal_hits + 1))
    return dcg / idcg if idcg else 0.0
