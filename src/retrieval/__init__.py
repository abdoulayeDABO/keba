"""Recherche dense et hybride (BM25 + dense, fusion RRF)."""

from retrieval.hybrid_retriever import (
    HybridRetriever,
    RetrieverConfig,
    load_retriever_config,
    reciprocal_rank_fusion,
)
from retrieval.retriever import Retriever, SearchResult

__all__ = [
    "HybridRetriever",
    "Retriever",
    "RetrieverConfig",
    "SearchResult",
    "load_retriever_config",
    "reciprocal_rank_fusion",
]
