"""Découpage par article et gestion des métadonnées."""

from chunking.chunker import (
    ArticleChunk,
    chunk_by_article,
    is_toc_page,
    normalize_article,
)
from chunking.metadata_tagger import ChunkMetadata, tag_metadata
from chunking.overlap_manager import (
    count_tokens,
    split_long_text,
    split_long_text_by_tokens,
)

__all__ = [
    "ArticleChunk",
    "ChunkMetadata",
    "chunk_by_article",
    "count_tokens",
    "is_toc_page",
    "normalize_article",
    "split_long_text",
    "split_long_text_by_tokens",
    "tag_metadata",
]
