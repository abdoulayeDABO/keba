"""Magasin vectoriel Qdrant (dense, sparse optionnel, filtres payload)."""

from __future__ import annotations

import re
import uuid
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from indexing.base_store import StoreStats, VectorRecord, VectorStore
from retrieval.retriever import SearchResult


def _slug(value: str) -> str:
    """Convertit une chaîne en identifiant normalisé pour un nom de collection."""
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-") or "default"


def _point_id(chunk_id: str) -> str:
    """Dérive un identifiant de point UUID déterministe depuis un chunk_id."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, chunk_id))


def _build_filter(filters: Mapping[str, Any] | None) -> Any | None:
    """Construit un filtre Qdrant à partir d'un mapping de conditions."""
    if not filters:
        return None
    from qdrant_client.models import FieldCondition, Filter, MatchAny, MatchValue

    conditions: list[Any] = []
    for key, value in filters.items():
        if isinstance(value, (list, tuple, set)):
            conditions.append(
                FieldCondition(key=key, match=MatchAny(any=list(value)))
            )
        else:
            conditions.append(FieldCondition(key=key, match=MatchValue(value=value)))
    return Filter(must=conditions)


class QdrantStore(VectorStore):
    """Magasin vectoriel Qdrant avec support dense et sparse optionnel."""

    def __init__(
        self,
        dimension: int,
        *,
        path: str | Path = "data/vectordb/qdrant",
        url: str | None = None,
        api_key: str | None = None,
        embedding_model: str = "default",
        collection_version: str = "v1",
        collection_prefix: str = "keba",
        enable_sparse: bool = False,
        client: Any | None = None,
    ) -> None:
        """Configure la dimension, le stockage et les options de collection."""
        self._dimension = dimension
        self._path = Path(path)
        self._url = url
        self._api_key = api_key
        self._embedding_model = embedding_model
        self._collection_version = collection_version
        self._collection_prefix = collection_prefix
        self._enable_sparse = enable_sparse
        self._client = client

    @property
    def collection_name(self) -> str:
        """Retourne le nom de collection dérivé du modèle et de la version."""
        return (
            f"{self._collection_prefix}_{_slug(self._embedding_model)}_"
            f"{self._collection_version}"
        )

    def _get_client(self) -> Any:
        """Instancie le client Qdrant local ou distant à la demande."""
        if self._client is None:
            try:
                from qdrant_client import QdrantClient
            except ImportError as exc:
                raise RuntimeError(
                    "Le paquet 'qdrant-client' est requis : pip install qdrant-client"
                ) from exc
            if self._url:
                self._client = QdrantClient(url=self._url, api_key=self._api_key)
            else:
                self._path.mkdir(parents=True, exist_ok=True)
                self._client = QdrantClient(path=str(self._path))
        return self._client

    def _ensure_collection(self) -> None:
        """Crée la collection si elle n'existe pas encore."""
        client = self._get_client()
        if client.collection_exists(self.collection_name):
            return
        from qdrant_client.models import Distance, SparseVectorParams, VectorParams

        if self._enable_sparse:
            client.create_collection(
                collection_name=self.collection_name,
                vectors_config={
                    "dense": VectorParams(size=self._dimension, distance=Distance.COSINE)
                },
                sparse_vectors_config={"sparse": SparseVectorParams()},
            )
        else:
            client.create_collection(
                collection_name=self.collection_name,
                vectors_config=VectorParams(
                    size=self._dimension, distance=Distance.COSINE
                ),
            )

    def _vector(self, record: VectorRecord) -> Any:
        """Retourne la représentation du vecteur adaptée au mode dense ou sparse."""
        if not self._enable_sparse:
            return record.vector
        from qdrant_client.models import SparseVector

        vector: dict[str, Any] = {"dense": record.vector}
        if record.sparse:
            vector["sparse"] = SparseVector(
                indices=list(record.sparse), values=list(record.sparse.values())
            )
        return vector

    def upsert(self, records: list[VectorRecord]) -> int:
        """Insère ou remplace des points et retourne le nombre traité."""
        if not records:
            return 0
        self._ensure_collection()
        from qdrant_client.models import PointStruct

        points = [
            PointStruct(
                id=_point_id(record.chunk_id),
                vector=self._vector(record),
                payload={**record.payload, "chunk_id": record.chunk_id},
            )
            for record in records
        ]
        self._get_client().upsert(collection_name=self.collection_name, points=points)
        return len(points)

    def search(
        self,
        vector: list[float],
        top_k: int = 5,
        filters: Mapping[str, Any] | None = None,
    ) -> list[SearchResult]:
        """Recherche les points les plus proches et retourne les résultats."""
        if top_k <= 0:
            return []
        self._ensure_collection()
        query_filter = _build_filter(filters)
        client = self._get_client()
        using = "dense" if self._enable_sparse else None

        if hasattr(client, "query_points"):
            options: dict[str, Any] = {
                "collection_name": self.collection_name,
                "query": vector,
                "limit": top_k,
                "query_filter": query_filter,
            }
            if using is not None:
                options["using"] = using
            response = client.query_points(**options)
            points = response.points
        else:
            points = client.search(
                collection_name=self.collection_name,
                query_vector=vector,
                limit=top_k,
                query_filter=query_filter,
            )

        results: list[SearchResult] = []
        for point in points:
            payload = dict(point.payload or {})
            chunk_id = str(payload.pop("chunk_id", point.id))
            results.append(
                SearchResult(chunk_id=chunk_id, score=float(point.score), payload=payload)
            )
        return results

    def delete(self, chunk_ids: list[str]) -> int:
        """Supprime les points correspondant aux chunk_ids et retourne le total."""
        if not chunk_ids:
            return 0
        self._ensure_collection()
        from qdrant_client.models import PointIdsList

        self._get_client().delete(
            collection_name=self.collection_name,
            points_selector=PointIdsList(points=[_point_id(value) for value in chunk_ids]),
        )
        return len(chunk_ids)

    def stats(self) -> StoreStats:
        """Retourne le nombre de points, le nom de collection et la dimension."""
        self._ensure_collection()
        count = self._get_client().count(self.collection_name).count
        return StoreStats(
            count=int(count), name=self.collection_name, dimension=self._dimension
        )
