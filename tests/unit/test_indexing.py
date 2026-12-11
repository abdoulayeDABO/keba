from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from embedding.base_embedder import BaseEmbedder
from indexing.base_store import StoreStats, VectorRecord, VectorStore
from indexing.bm25_index import BM25Index, stem, tokenize
from indexing.chroma_store import ChromaStore, _build_where, _clean_metadata
from indexing.index_builder import (
    ChunkDocument,
    build_bm25,
    build_manifest,
    build_records,
    load_chunk_documents,
    store_records,
)
from indexing.manifest import IndexManifest, corpus_hash
from indexing.qdrant_store import QdrantStore, _point_id
from retrieval.retriever import SearchResult


class FakeEmbedder(BaseEmbedder):
    """Fournit un embedder factice déterministe pour les tests d'indexation."""

    @property
    def model_name(self) -> str:
        return "fake"

    @property
    def dimension(self) -> int:
        return 2

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[float(len(text)), 1.0] for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]


class FakeStore(VectorStore):
    """Fournit un store vectoriel en mémoire qui enregistre les enregistrements."""

    def __init__(self) -> None:
        self.records: list[VectorRecord] = []

    def upsert(self, records: list[VectorRecord]) -> int:
        self.records.extend(records)
        return len(records)

    def search(
        self,
        vector: list[float],
        top_k: int = 5,
        filters: Mapping[str, Any] | None = None,
    ) -> list[SearchResult]:
        return []

    def delete(self, chunk_ids: list[str]) -> int:
        return 0

    def stats(self) -> StoreStats:
        return StoreStats(count=len(self.records))


def test_tokenize_and_stem() -> None:
    """Vérifie la tokenisation et la racinisation des textes."""
    assert stem("obligations") == "oblig"
    assert stem("contrat") == "contrat"
    assert tokenize("Les obligations du contrat") == ["oblig", "contrat"]


def test_bm25_save_and_load(tmp_path: Path) -> None:
    """Vérifie la sauvegarde et le rechargement d'un index BM25."""
    index = BM25Index()
    index.add("c1", "Le contrat de travail", {"code": "CDT"})
    index.add("c2", "Le code pénal", {"code": "Pénal"})

    path = tmp_path / "bm25.json"
    index.save(path)
    loaded = BM25Index.load(path)

    assert len(loaded) == 2


def test_bm25_search() -> None:
    """Vérifie la recherche BM25 sur des documents indexés."""
    pytest.importorskip("rank_bm25")
    index = BM25Index()
    index.add("c1", "Le contrat de travail")
    index.add("c2", "Le code pénal")

    results = index.search("contrat", top_k=1)

    assert results[0].chunk_id == "c1"


def test_manifest_roundtrip(tmp_path: Path) -> None:
    """Vérifie la sauvegarde et le rechargement du manifeste d'index."""
    manifest = IndexManifest.create(
        embedding_model="BAAI/bge-m3",
        embedding_dim=1024,
        chunker_version="v1",
        corpus_hash=corpus_hash(["b", "a"]),
        documents=6,
        chunks=3250,
    )
    path = tmp_path / "index_manifest.json"
    manifest.save(path)

    assert IndexManifest.load(path) == manifest
    assert manifest.index_id == "keba_baai-bge-m3_v1"


def test_corpus_hash_is_order_independent() -> None:
    """Vérifie que l'empreinte du corpus ne dépend pas de l'ordre des documents."""
    assert corpus_hash(["a", "b"]) == corpus_hash(["b", "a"])
    assert corpus_hash(["a"]) != corpus_hash(["b"])


def test_chroma_metadata_and_filters() -> None:
    """Vérifie le nettoyage des métadonnées et la construction des filtres Chroma."""
    assert _clean_metadata({"a": None, "b": 1, "c": ["x"]}) == {
        "b": 1,
        "c": '["x"]',
    }
    assert _build_where(None) is None
    assert _build_where({"code": "CDT"}) == {"code": "CDT"}
    assert _build_where({"code": ["CDT", "Pénal"]}) == {
        "code": {"$in": ["CDT", "Pénal"]}
    }
    assert _build_where({"a": 1, "b": 2}) == {"$and": [{"a": 1}, {"b": 2}]}


def test_versioned_collection_names() -> None:
    """Vérifie la construction des noms de collection versionnés."""
    chroma = ChromaStore(embedding_model="BAAI/bge-m3", collection_version="v1")
    qdrant = QdrantStore(
        1024, embedding_model="BAAI/bge-m3", collection_version="v1"
    )

    assert chroma.collection_name == "keba_baai-bge-m3_v1"
    assert qdrant.collection_name == "keba_baai-bge-m3_v1"


def test_qdrant_point_ids_are_stable() -> None:
    """Vérifie que les identifiants de points Qdrant sont stables et distincts."""
    assert _point_id("COCC.pdf:1:1:0") == _point_id("COCC.pdf:1:1:0")
    assert _point_id("a") != _point_id("b")


def test_load_chunk_documents(tmp_path: Path) -> None:
    """Vérifie le chargement des chunks depuis un fichier JSONL."""
    path = tmp_path / "code.jsonl"
    path.write_text(
        json.dumps(
            {
                "chunk_id": "code:1:0",
                "text": "Article 1",
                "embedding_text": "Code, article 1\nArticle 1",
                "chunk_type": "article",
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    documents = load_chunk_documents([path])

    assert documents[0].chunk_id == "code:1:0"
    assert documents[0].embedding_text == "Code, article 1\nArticle 1"
    assert documents[0].payload["text"] == "Article 1"
    assert "embedding_text" not in documents[0].payload


def test_build_records_and_store() -> None:
    """Vérifie la construction des enregistrements vectoriels et leur stockage."""
    documents = [
        ChunkDocument("c1", "court", {"text": "court"}),
        ChunkDocument("c2", "plus long", {"text": "plus long"}),
    ]

    records = build_records(documents, FakeEmbedder(), batch_size=1)
    store = FakeStore()
    stored = store_records(records, store, batch_size=1)

    assert [record.chunk_id for record in records] == ["c1", "c2"]
    assert records[0].vector == [5.0, 1.0]
    assert stored == 2
    assert len(store.records) == 2


def test_build_bm25_and_manifest() -> None:
    """Vérifie la construction de l'index BM25 et du manifeste correspondant."""
    documents = [
        ChunkDocument("c1", "contrat de travail", {"text": "contrat"}),
        ChunkDocument("c2", "code pénal", {"text": "pénal"}),
    ]

    index = build_bm25(documents)
    manifest = build_manifest(
        documents,
        embedding_model="fake",
        embedding_dim=2,
        chunker_version="v1",
        corpus_hash=corpus_hash(["a", "b"]),
        document_count=1,
    )

    assert len(index) == 2
    assert manifest.chunks == 2
    assert manifest.documents == 1
