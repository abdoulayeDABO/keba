#!/usr/bin/env python3
"""Construit les chunks : chargement, nettoyage, découpage et export."""

from __future__ import annotations

import argparse
import json
import os
from dataclasses import asdict
from pathlib import Path
from typing import Any

from chunking.chunker import ArticleChunk, chunk_by_article
from embedding.cached_embedder import CachedEmbedder
from embedding.embedding_cache import EmbeddingCache
from embedding.factory import make_embedder
from embedding.local_embedder import DEFAULT_MODEL
from indexing.chroma_store import ChromaStore
from indexing.index_builder import (
    build_bm25,
    build_manifest,
    build_records,
    load_chunk_documents,
    store_records,
)
from indexing.manifest import corpus_hash
from indexing.qdrant_store import QdrantStore
from ingestion.cleaner import clean_pages, split_toc_pages
from ingestion.loader import (
    DocumentLoadError,
    load_pdf,
    scan_raw_dir,
)
from ingestion.state import IngestionState, is_unchanged, load_state, save_state


def _chunk_payload(chunk: ArticleChunk) -> dict[str, Any]:
    """Convertit un chunk en dictionnaire sérialisable pour JSON."""
    payload = asdict(chunk)
    payload["embedding_text"] = chunk.embedding_text
    return payload


def _write_jsonl(chunks: list[ArticleChunk], path: Path) -> None:
    """Écrit les chunks au format JSONL dans le fichier indiqué."""
    with path.open("w", encoding="utf-8") as handle:
        for chunk in chunks:
            handle.write(json.dumps(_chunk_payload(chunk), ensure_ascii=False) + "\n")


def main() -> int:
    """Exécute le pipeline d'indexation depuis la ligne de commande."""
    parser = argparse.ArgumentParser(description="Indexation des documents bruts.")
    parser.add_argument("--raw-dir", default="data/raw", help="Dossier des PDF.")
    parser.add_argument("--out-dir", default="data/processed", help="Dossier de sortie.")
    parser.add_argument("--sources", default=None, help="Fichier sources.txt.")
    parser.add_argument("--env", default=None, help="Profil de configuration.")
    parser.add_argument("--limit", type=int, default=None, help="Nombre max de PDF.")
    parser.add_argument(
        "--engine",
        choices=("auto", "pymupdf", "pdftotext"),
        default="auto",
        help="Moteur d'extraction PDF.",
    )
    parser.add_argument("--force", action="store_true", help="Réingérer même si inchangé.")
    parser.add_argument("--dry-run", action="store_true", help="Ne rien écrire sur disque.")
    parser.add_argument("--embed", action="store_true", help="Calculer les embeddings.")
    parser.add_argument(
        "--embedding-model",
        default=os.getenv("EMBEDDINGS_MODEL", DEFAULT_MODEL),
        help="Modèle d'embedding local ou OpenAI (défaut : EMBEDDINGS_MODEL).",
    )
    parser.add_argument(
        "--store",
        choices=("none", "chroma", "qdrant"),
        default="none",
        help="Magasin vectoriel cible.",
    )
    parser.add_argument("--collection-version", default="v1", help="Version de collection.")
    parser.add_argument(
        "--vectordb-path", default="data/vectordb", help="Dossier des index vectoriels."
    )
    parser.add_argument(
        "--cache", default="data/cache/embeddings.sqlite", help="Cache SQLite."
    )
    parser.add_argument(
        "--bm25", action="store_true", help="Construire l'index BM25 local."
    )
    parser.add_argument(
        "--bm25-out", default="data/processed/bm25.json", help="Sortie BM25."
    )
    parser.add_argument(
        "--manifest-out",
        default="data/processed/index_manifest.json",
        help="Sortie du manifeste.",
    )
    args = parser.parse_args()

    raw_dir = Path(args.raw_dir)
    try:
        documents = scan_raw_dir(raw_dir, args.sources)
    except DocumentLoadError as exc:
        print(exc)
        return 1
    if args.limit is not None:
        documents = documents[: args.limit]
    if not documents:
        print(f"Aucun PDF trouvé dans {raw_dir}")
        return 1

    out_dir = Path(args.out_dir)
    state_path = out_dir / "ingestion_state.json"
    states = load_state(state_path)
    if not args.dry_run:
        out_dir.mkdir(parents=True, exist_ok=True)

    total_chunks = 0
    for document in documents:
        document_id = document.path.name
        if not args.force and is_unchanged(states, document_id, document.sha256):
            previous = states[document_id]
            total_chunks += previous.chunks
            print(f"{document_id} : inchangé, {previous.chunks} chunks")
            continue

        try:
            pages = load_pdf(document.path, engine=args.engine)
        except DocumentLoadError as exc:
            print(f"[ignoré] {document_id} : {exc}")
            if not args.dry_run:
                states[document_id] = IngestionState(
                    document_id=document_id,
                    sha256=document.sha256,
                    status="failed",
                )
            continue

        cleaned = clean_pages(pages)
        body_pages, toc_pages = split_toc_pages(cleaned)
        status = "projet" if "ohada" in document_id.lower() else "final"
        metadata = {
            "source": document_id,
            "code": document.path.stem,
            "title": document.path.stem,
            "url": document.url or "",
            "status": status,
        }
        chunks = chunk_by_article(body_pages, metadata)
        total_chunks += len(chunks)

        if not args.dry_run:
            stem = document.path.stem
            _write_jsonl(chunks, out_dir / f"{stem}.jsonl")
            states[document_id] = IngestionState(
                document_id=document_id,
                sha256=document.sha256,
                status="done",
                articles=len({chunk.parent_id for chunk in chunks}),
                chunks=len(chunks),
            )

        print(
            f"{document_id} : {len(pages)} pages, "
            f"{len(toc_pages)} sommaire(s), {len(chunks)} chunks"
        )

    if not args.dry_run:
        save_state(state_path, states)

    if not args.dry_run and (args.embed or args.bm25):
        chunk_documents = load_chunk_documents(sorted(out_dir.glob("*.jsonl")))

        if args.bm25:
            bm25 = build_bm25(chunk_documents)
            bm25.save(args.bm25_out)
            print(f"BM25 : {len(bm25)} chunks → {args.bm25_out}")

        if args.embed:
            embedder = make_embedder(args.embedding_model)
            cache = EmbeddingCache(args.cache)
            cached = CachedEmbedder(embedder, cache)
            records = build_records(chunk_documents, cached)

            stored = 0
            if args.store == "chroma":
                store = ChromaStore(
                    Path(args.vectordb_path) / "chroma",
                    embedding_model=embedder.model_name,
                    collection_version=args.collection_version,
                )
                stored = store_records(records, store)
            elif args.store == "qdrant":
                store = QdrantStore(
                    embedder.dimension,
                    path=Path(args.vectordb_path) / "qdrant",
                    embedding_model=embedder.model_name,
                    collection_version=args.collection_version,
                )
                stored = store_records(records, store)

            done_states = [state for state in states.values() if state.status == "done"]
            manifest = build_manifest(
                chunk_documents,
                embedding_model=embedder.model_name,
                embedding_dim=embedder.dimension,
                chunker_version="v1",
                corpus_hash=corpus_hash([state.sha256 for state in done_states]),
                document_count=len(done_states),
                version=args.collection_version,
                config_snapshot={
                    "store": args.store,
                    "collection_version": args.collection_version,
                },
            )
            manifest.save(args.manifest_out)
            cache.close()
            print(
                f"Embeddings : {len(records)} chunks, {stored} stockés, "
                f"manifeste → {args.manifest_out}"
            )

    print(f"Total : {total_chunks} chunks")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
