"""Recherche hybride : RAG Fusion des classements dense et BM25."""

from __future__ import annotations

import copy
import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from retrieval.fusion import deduplicate_results, reciprocal_rank_fusion
from retrieval.parent_resolver import ParentResolver
from retrieval.retriever import Retriever, SearchResult
from retrieval.synonyms import expand_query

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "retriever_config.yaml"


@dataclass(frozen=True, slots=True)
class RetrieverConfig:
    """Configuration du retriever hybride (top-k, poids RRF, fusion, etc.)."""

    dense_top_k: int = 5
    bm25_top_k: int = 5
    rrf_k: int = 60
    dense_weight: float = 0.6
    bm25_weight: float = 0.4
    final_top_n: int = 10
    min_score: float = 0.25
    rag_fusion_enabled: bool = True
    rag_fusion_variants: int = 4
    parent_document: bool = True


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Fusionne récursivement deux dictionnaires sans modifier les originaux."""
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
        raise ValueError(f"Configuration invalide : {config_path}")  # noqa: TRY004

    profile = (env or os.getenv("APP_ENV") or "test").strip().lower()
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
        parent_document=bool(final.get("parent_document", True)),
    )


@dataclass(frozen=True, slots=True)
class RetrievalOutcome:
    """Résultat d'une recherche avec indicateur de refus."""

    results: list[SearchResult]
    refused: bool


class HybridRetriever:
    """Combine les classements dense et BM25 via RRF et résolution parente."""

    def __init__(
        self,
        dense: Retriever,
        bm25: Retriever,
        config: RetrieverConfig | None = None,
        *,
        parent_resolver: ParentResolver | None = None,
        expand_queries: bool = True,
    ) -> None:
        """Initialise le retriever hybride et sa configuration."""
        self._dense = dense
        self._bm25 = bm25
        self._config = config or load_retriever_config()
        self._parent_resolver = parent_resolver
        self._expand_queries = expand_queries

    def search(
        self,
        query: str,
        top_k: int | None = None,
        filters: Mapping[str, Any] | None = None,
    ) -> list[SearchResult]:
        """Recherche les résultats pour une requête unique."""
        return self.search_variants([query], top_k=top_k, filters=filters)

    def search_variants(
        self,
        variants: list[str],
        top_k: int | None = None,
        filters: Mapping[str, Any] | None = None,
    ) -> list[SearchResult]:
        """Recherche sur plusieurs variantes, fusionne puis déduplique les résultats."""
        rankings: list[list[str]] = []
        weights: list[float] = []
        by_id: dict[str, SearchResult] = {}

        for variant in variants:
            query = expand_query(variant) if self._expand_queries else variant
            dense_results = [
                result
                for result in self._dense.search(
                    query, self._config.dense_top_k, filters
                )
                if result.score >= self._config.min_score
            ]
            bm25_results = self._bm25.search(query, self._config.bm25_top_k, filters)

            rankings.append([result.chunk_id for result in dense_results])
            weights.append(self._config.dense_weight)
            rankings.append([result.chunk_id for result in bm25_results])
            weights.append(self._config.bm25_weight)

            for result in dense_results + bm25_results:
                by_id.setdefault(result.chunk_id, result)

        fused = reciprocal_rank_fusion(rankings, k=self._config.rrf_k, weights=weights)
        results = [
            SearchResult(
                chunk_id=chunk_id,
                score=score,
                payload=by_id[chunk_id].payload,
            )
            for chunk_id, score in fused
        ]

        if self._config.parent_document and self._parent_resolver is not None:
            results = self._parent_resolver.resolve(results)
        results = deduplicate_results(results, by_parent=self._config.parent_document)

        limit = top_k if top_k is not None else self._config.final_top_n
        return results[:limit]

    def search_with_variants(
        self,
        query: str,
        variants: list[str],
        top_k: int | None = None,
        filters: Mapping[str, Any] | None = None,
    ) -> list[SearchResult]:
        """Recherche en incluant la question originale et ses variantes."""
        queries = [query] + [variant for variant in variants if variant != query]
        return self.search_variants(queries, top_k=top_k, filters=filters)

    def search_with_status(
        self,
        query: str,
        top_k: int | None = None,
        filters: Mapping[str, Any] | None = None,
    ) -> RetrievalOutcome:
        """Retourne les résultats accompagnés de l'indicateur de refus."""
        results = self.search(query, top_k=top_k, filters=filters)
        return RetrievalOutcome(results=results, refused=not results)
