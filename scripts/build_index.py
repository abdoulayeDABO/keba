#!/usr/bin/env python3
"""Construit l'index : charge les PDF et découpe par article."""

from __future__ import annotations

import argparse
from pathlib import Path

from chunking.chunker import chunk_by_article
from ingestion.loader import DocumentLoadError, load_pdf


def main() -> int:
    parser = argparse.ArgumentParser(description="Indexation des documents bruts.")
    parser.add_argument("--raw-dir", default="data/raw", help="Dossier des PDF.")
    parser.add_argument("--env", default=None, help="Profil de configuration.")
    parser.add_argument("--limit", type=int, default=None, help="Nombre max de PDF.")
    args = parser.parse_args()

    raw_dir = Path(args.raw_dir)
    pdfs = sorted(raw_dir.glob("*.pdf"))
    if args.limit is not None:
        pdfs = pdfs[: args.limit]
    if not pdfs:
        print(f"Aucun PDF trouvé dans {raw_dir}")
        return 1

    total_chunks = 0
    for pdf in pdfs:
        try:
            pages = load_pdf(pdf)
        except DocumentLoadError as exc:
            print(f"[ignoré] {pdf.name} : {exc}")
            continue
        chunks = chunk_by_article(pages, {"source": pdf.name})
        total_chunks += len(chunks)
        print(f"{pdf.name} : {len(pages)} pages, {len(chunks)} chunks")

    print(f"Total : {total_chunks} chunks")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
