"""Magasin vectoriel Chroma, collection versionnée par modèle."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from indexing.base_store import StoreStats, VectorRecord, VectorStore
from retrieval.retriever import SearchResult


def _slug(value: str) -> str:
    """Convertit une chaîne en identifiant normalisé pour un nom de collection."""
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-") or "default"


def _scalar(value: Any) -> str | int | float | bool:
    """Convertit une valeur en type scalaire acceptable par Chroma."""
    if isinstance(value, (str, int, float, bool)):
        return value
    return json.dumps(value, ensure_ascii=False)


def _clean_metadata(payload: Mapping[str, Any]) -> dict[str, str | int | float | bool]:
    """Nettoie un payload en écartant les valeurs nulles et en aplatissant le reste."""
    return {key: _scalar(value) for key, value in payload.items() if value is not None}


def _flatten_metadata(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Remonte les champs du bloc `metadata` au niveau racine.

    Chroma n'accepte que des valeurs scalaires et filtre sur les clés racines :
    sans cet aplatissement, les filtres `status`/`code` ne fonctionnent pas.
    """
    flat = dict(payload)
    nested = flat.pop("metadata", None)
    if isinstance(nested, Mapping):
        for key, value in nested.items():
            flat.setdefault(key, value)
    return flat


def _build_where(filters: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """Construit une clause de filtrage Chroma à partir d'un mapping."""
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
    """Magasin vectoriel Chroma avec une collection versionnée par modèle."""

    def __init__(
        self,
        path: str | Path = "data/vectordb/chroma",
        *,
        embedding_model: str = "default",
        collection_version: str = "v1",
        collection_prefix: str = "keba",
        client: Any | None = None,
    ) -> None:
        """Configure le chemin, le nom de collection et le client optionnel."""
        self._path = Path(path)
        self._embedding_model = embedding_model
        self._collection_version = collection_version
        self._collection_prefix = collection_prefix
        self._client = client
        self._collection: Any | None = None

    @property
    def collection_name(self) -> str:
        """Retourne le nom de collection dérivé du modèle et de la version.

        Chroma limite les noms de collection à 63 caractères : les identifiants de
        modèles longs sont tronqués avec un suffixe de hachage pour rester uniques.
        """
        prefix = f"{self._collection_prefix}_"
        suffix = f"_{self._collection_version}"
        slug = _slug(self._embedding_model)
        budget = 63 - len(prefix) - len(suffix)
        if len(slug) > budget:
            digest = hashlib.sha1(slug.encode("utf-8")).hexdigest()[:8]
            slug = f"{slug[: budget - len(digest) - 1]}-{digest}"
        return f"{prefix}{slug}{suffix}"

    def _get_client(self) -> Any:
        """Instancie le client Chroma persistant à la demande."""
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
        """Récupère ou crée la collection Chroma avec une distance cosinus."""
        if self._collection is None:
            self._collection = self._get_client().get_or_create_collection(
                name=self.collection_name,
                metadata={"hnsw:space": "cosine"},
            )
        return self._collection

    def upsert(self, records: list[VectorRecord]) -> int:
        """Insère ou remplace des vecteurs et retourne le nombre traité."""
        if not records:
            return 0
        self._get_collection().upsert(
            ids=[record.chunk_id for record in records],
            embeddings=[record.vector for record in records],
            metadatas=[
                _clean_metadata(_flatten_metadata(record.payload))
                for record in records
            ],
            documents=[str(record.payload.get("text", "")) for record in records],
        )
        return len(records)

    def search(
        self,
        vector: list[float],
        top_k: int = 5,
        filters: Mapping[str, Any] | None = None,
    ) -> list[SearchResult]:
        """Recherche les vecteurs les plus proches selon une distance cosinus."""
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
        """Supprime des chunk_ids et retourne le nombre demandé."""
        if not chunk_ids:
            return 0
        self._get_collection().delete(ids=chunk_ids)
        return len(chunk_ids)

    def stats(self) -> StoreStats:
        """Retourne le nombre d'éléments et le nom de la collection."""
        return StoreStats(count=self._get_collection().count(), name=self.collection_name)
