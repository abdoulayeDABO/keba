#!/usr/bin/env python3
"""Construit les chunks : chargement, nettoyage, découpage et export."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from chunking.chunker import ArticleChunk, chunk_by_article
from ingestion.cleaner import clean_pages, split_toc_pages
from ingestion.loader import (
    DocumentLoadError,
    ExtractionEngine,
    load_pdf,
    scan_raw_dir,
)
from ingestion.state import IngestionState, is_unchanged, load_state, save_state


def _chunk_payload(chunk: ArticleChunk) -> dict[str, Any]:
    payload = asdict(chunk)
    payload["embedding_text"] = chunk.embedding_text
    return payload


def _write_jsonl(chunks: list[ArticleChunk], path: Path) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for chunk in chunks:
            handle.write(json.dumps(_chunk_payload(chunk), ensure_ascii=False) + "\n")


def _write_markdown(chunks: list[ArticleChunk], path: Path) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for chunk in chunks:
            handle.write(f"## Article {chunk.article}\n\n")
            if chunk.context_prefix:
                handle.write(f"*{chunk.context_prefix}*\n\n")
            handle.write(f"{chunk.text}\n\n")


def _write_toc(pages: list[Any], path: Path) -> None:
    with path.open("w", encoding="utf-8") as handle:
        handle.write("# Sommaire\n\n")
        for page in pages:
            handle.write(f"## Page PDF {page.page_number}\n\n{page.text}\n\n")


def main() -> int:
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
            _write_markdown(chunks, out_dir / f"{stem}.md")
            if toc_pages:
                _write_toc(toc_pages, out_dir / f"{stem}.toc.md")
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

    print(f"Total : {total_chunks} chunks")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
