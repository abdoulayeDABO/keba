"""Orchestration chunks → embeddings → index."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from embedding.base_embedder import BaseEmbedder
from indexing.base_store import VectorRecord, VectorStore
from indexing.bm25_index import BM25Index
from indexing.manifest import IndexManifest


@dataclass(frozen=True, slots=True)
class ChunkDocument:
    chunk_id: str
    embedding_text: str
    payload: dict[str, Any]


def load_chunk_documents(paths: Iterable[str | Path]) -> list[ChunkDocument]:
    documents: list[ChunkDocument] = []
    for raw_path in paths:
        path = Path(raw_path)
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            raw = json.loads(line)
            payload = {
                key: value
                for key, value in raw.items()
                if key not in {"chunk_id", "embedding_text"}
            }
            documents.append(
                ChunkDocument(
                    chunk_id=str(raw["chunk_id"]),
                    embedding_text=str(raw.get("embedding_text") or raw.get("text") or ""),
                    payload=payload,
                )
            )
    return documents


def build_records(
    documents: list[ChunkDocument],
    embedder: BaseEmbedder,
    *,
    batch_size: int = 64,
) -> list[VectorRecord]:
    records: list[VectorRecord] = []
    for start in range(0, len(documents), batch_size):
        batch = documents[start : start + batch_size]
        vectors = embedder.embed_documents(
            [document.embedding_text for document in batch]
        )
        for document, vector in zip(batch, vectors, strict=True):
            records.append(
                VectorRecord(
                    chunk_id=document.chunk_id,
                    vector=vector,
                    payload=document.payload,
                )
            )
    return records


def build_bm25(documents: list[ChunkDocument]) -> BM25Index:
    index = BM25Index()
    index.add_many(
        [
            {
                "chunk_id": document.chunk_id,
                "text": document.embedding_text,
                "payload": document.payload,
            }
            for document in documents
        ]
    )
    return index


def build_manifest(
    documents: list[ChunkDocument],
    *,
    embedding_model: str,
    embedding_dim: int,
    chunker_version: str,
    corpus_hash: str,
    document_count: int,
    version: str = "v1",
    config_snapshot: dict[str, Any] | None = None,
) -> IndexManifest:
    return IndexManifest.create(
        embedding_model=embedding_model,
        embedding_dim=embedding_dim,
        chunker_version=chunker_version,
        corpus_hash=corpus_hash,
        documents=document_count,
        chunks=len(documents),
        version=version,
        config_snapshot=config_snapshot,
    )


def store_records(
    records: list[VectorRecord],
    store: VectorStore,
    *,
    batch_size: int = 64,
) -> int:
    total = 0
    for start in range(0, len(records), batch_size):
        total += store.upsert(records[start : start + batch_size])
    return total
