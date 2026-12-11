"""Embeddings et cache de vecteurs."""

from embedding.base_embedder import BaseEmbedder
from embedding.cached_embedder import CachedEmbedder
from embedding.embedding_cache import EmbeddingCache
from embedding.factory import make_embedder, resolve_embedding_provider
from embedding.local_embedder import DEFAULT_MODEL, LocalEmbedder
from embedding.openai_embedder import OpenAIEmbedder

__all__ = [
    "DEFAULT_MODEL",
    "BaseEmbedder",
    "CachedEmbedder",
    "EmbeddingCache",
    "LocalEmbedder",
    "OpenAIEmbedder",
    "make_embedder",
    "resolve_embedding_provider",
]
