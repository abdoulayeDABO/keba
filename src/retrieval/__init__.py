"""Recherche dense, BM25 et hybride (RAG Fusion)."""

from retrieval.bm25_retriever import BM25Retriever
from retrieval.dense_retriever import DenseRetriever
from retrieval.filters import apply_filters, matches
from retrieval.fusion import deduplicate_results, reciprocal_rank_fusion
from retrieval.hybrid_retriever import (
    HybridRetriever,
    RetrievalOutcome,
    RetrieverConfig,
    load_retriever_config,
)
from retrieval.latency import LatencyBudget
from retrieval.parent_resolver import ParentDocument, ParentResolver
from retrieval.query_variants import QueryVariantGenerator
from retrieval.retriever import Retriever, SearchResult
from retrieval.synonyms import expand_query

__all__ = [
    "BM25Retriever",
    "DenseRetriever",
    "HybridRetriever",
    "LatencyBudget",
    "ParentDocument",
    "ParentResolver",
    "QueryVariantGenerator",
    "RetrievalOutcome",
    "Retriever",
    "RetrieverConfig",
    "SearchResult",
    "apply_filters",
    "deduplicate_results",
    "expand_query",
    "load_retriever_config",
    "matches",
    "reciprocal_rank_fusion",
]
