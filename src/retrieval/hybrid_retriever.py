"""Recherche hybride : fusion RRF des classements dense et BM25."""

from __future__ import annotations

import copy
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

import yaml

from retrieval.retriever import Retriever, SearchResult

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "retriever_config.yaml"


@dataclass(frozen=True, slots=True)
class RetrieverConfig:
    dense_top_k: int = 5
    bm25_top_k: int = 5
    rrf_k: int = 60
    dense_weight: float = 0.6
    bm25_weight: float = 0.4
    final_top_n: int = 10
    min_score: float = 0.25
    rag_fusion_enabled: bool = True
    rag_fusion_variants: int = 4


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(base)
    for key, value in override.items():
        current = result.get(key)
        if isinstance(value, dict) and isinstance(current, dict):
            result[key] = _deep_merge(current, value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def load_retriever_config(
    env: str | None = None,
    path: str | Path | None = None,
) -> RetrieverConfig:
    """Charge `config/retriever_config.yaml` pour le profil demandé."""
    config_path = Path(path) if path is not None else DEFAULT_CONFIG_PATH
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    if not isinstance(raw, dict):
        raise ValueError(f"Configuration invalide : {config_path}")

    profile = (env or os.getenv("APP_ENV") or "local").strip().lower()
    defaults = raw.get("defaults") or {}
    profiles = raw.get("profiles") or {}
    if profile not in profiles:
        raise ValueError(f"Profil '{profile}' absent de {config_path}")
    merged = _deep_merge(defaults, profiles[profile])

    fusion = merged.get("fusion", {})
    weights = fusion.get("weights", {})
    final = merged.get("final", {})
    rag_fusion = merged.get("rag_fusion", {})
    return RetrieverConfig(
        dense_top_k=int(merged.get("dense", {}).get("top_k", 5)),
        bm25_top_k=int(merged.get("bm25", {}).get("top_k", 5)),
        rrf_k=int(fusion.get("k", 60)),
        dense_weight=float(weights.get("dense", 0.6)),
        bm25_weight=float(weights.get("bm25", 0.4)),
        final_top_n=int(final.get("top_n", 10)),
        min_score=float(final.get("min_score", 0.25)),
        rag_fusion_enabled=bool(rag_fusion.get("enabled", True)),
        rag_fusion_variants=int(rag_fusion.get("n_variants", 4)),
    )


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


class HybridRetriever:
    def __init__(
        self,
        dense: Retriever,
        bm25: Retriever,
        config: RetrieverConfig | None = None,
    ) -> None:
        self._dense = dense
        self._bm25 = bm25
        self._config = config or load_retriever_config()

    def search(self, query: str, top_k: int | None = None) -> list[SearchResult]:
        dense_results = [
            result
            for result in self._dense.search(query, self._config.dense_top_k)
            if result.score >= self._config.min_score
        ]
        bm25_results = self._bm25.search(query, self._config.bm25_top_k)
        rankings = [
            [result.chunk_id for result in dense_results],
            [result.chunk_id for result in bm25_results],
        ]
        fused = reciprocal_rank_fusion(
            rankings,
            k=self._config.rrf_k,
            weights=[self._config.dense_weight, self._config.bm25_weight],
        )
        by_id = {result.chunk_id: result for result in dense_results + bm25_results}
        limit = top_k if top_k is not None else self._config.final_top_n
        return [
            SearchResult(
                chunk_id=chunk_id,
                score=score,
                payload=by_id[chunk_id].payload,
            )
            for chunk_id, score in fused[:limit]
        ]
