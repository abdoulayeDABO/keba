"""Magasin vectoriel Chroma, collection versionnée par modèle."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Mapping

from indexing.base_store import StoreStats, VectorRecord, VectorStore
from retrieval.retriever import SearchResult


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-") or "default"


def _scalar(value: Any) -> str | int | float | bool:
    if isinstance(value, (str, int, float, bool)):
        return value
    return json.dumps(value, ensure_ascii=False)


def _clean_metadata(payload: Mapping[str, Any]) -> dict[str, str | int | float | bool]:
    return {key: _scalar(value) for key, value in payload.items() if value is not None}


def _build_where(filters: Mapping[str, Any] | None) -> dict[str, Any] | None:
    if not filters:
        return None
    conditions: list[dict[str, Any]] = []
    for key, value in filters.items():
        if isinstance(value, (list, tuple, set)):
            conditions.append({key: {"$in": list(value)}})
        else:
            conditions.append({key: value})
    if len(conditions) == 1:
        return conditions[0]
    return {"$and": conditions}


class ChromaStore(VectorStore):
    def __init__(
        self,
        path: str | Path = "data/vectordb/chroma",
        *,
        embedding_model: str = "default",
        collection_version: str = "v1",
        collection_prefix: str = "kebaa",
        client: Any | None = None,
    ) -> None:
        self._path = Path(path)
        self._embedding_model = embedding_model
        self._collection_version = collection_version
        self._collection_prefix = collection_prefix
        self._client = client
        self._collection: Any | None = None

    @property
    def collection_name(self) -> str:
        return (
            f"{self._collection_prefix}_{_slug(self._embedding_model)}_"
            f"{self._collection_version}"
        )

    def _get_client(self) -> Any:
        if self._client is None:
            try:
                import chromadb
            except ImportError as exc:
                raise RuntimeError(
                    "Le paquet 'chromadb' est requis : pip install chromadb"
                ) from exc
            self._path.mkdir(parents=True, exist_ok=True)
            self._client = chromadb.PersistentClient(path=str(self._path))
        return self._client

    def _get_collection(self) -> Any:
        if self._collection is None:
            self._collection = self._get_client().get_or_create_collection(
                name=self.collection_name,
                metadata={"hnsw:space": "cosine"},
            )
        return self._collection

    def upsert(self, records: list[VectorRecord]) -> int:
        if not records:
            return 0
        self._get_collection().upsert(
            ids=[record.chunk_id for record in records],
            embeddings=[record.vector for record in records],
            metadatas=[_clean_metadata(record.payload) for record in records],
            documents=[str(record.payload.get("text", "")) for record in records],
        )
        return len(records)

    def search(
        self,
        vector: list[float],
        top_k: int = 5,
        filters: Mapping[str, Any] | None = None,
    ) -> list[SearchResult]:
        if top_k <= 0:
            return []
        result = self._get_collection().query(
            query_embeddings=[vector],
            n_results=top_k,
            where=_build_where(filters),
            include=["metadatas", "documents", "distances"],
        )
        ids = result.get("ids") or [[]]
        distances = result.get("distances") or [[]]
        metadatas = result.get("metadatas") or [[]]
        documents = result.get("documents") or [[]]

        results: list[SearchResult] = []
        for index, chunk_id in enumerate(ids[0]):
            payload = dict(metadatas[0][index] or {})
            if documents[0][index] is not None:
                payload["text"] = documents[0][index]
            distance = float(distances[0][index])
            results.append(
                SearchResult(chunk_id=chunk_id, score=1.0 - distance, payload=payload)
            )
        return results

    def delete(self, chunk_ids: list[str]) -> int:
        if not chunk_ids:
            return 0
        self._get_collection().delete(ids=chunk_ids)
        return len(chunk_ids)

    def stats(self) -> StoreStats:
        return StoreStats(count=self._get_collection().count(), name=self.collection_name)
