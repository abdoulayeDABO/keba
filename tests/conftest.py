from __future__ import annotations

import importlib.util
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from chunking.chunker import ArticleChunk, chunk_by_article
from ingestion.cleaner import clean_pages, split_toc_pages
from ingestion.loader import load_pdf, scan_raw_dir

RAW = Path(__file__).resolve().parents[1] / "data" / "raw"


def _engine_available() -> bool:
    """Indique si un extracteur PDF (PyMuPDF ou pdftotext) est disponible."""
    return (
        importlib.util.find_spec("fitz") is not None
        or shutil.which("pdftotext") is not None
    )


@pytest.fixture(scope="module")
def corpus_chunks() -> dict[str, list[ArticleChunk]]:
    """Fournit les chunks d'articles extraits du corpus local, par nom de fichier."""
    if not RAW.exists():
        pytest.skip("corpus local absent")
    if not _engine_available():
        pytest.skip("aucun extracteur PDF disponible")

    result: dict[str, list[ArticleChunk]] = {}
    for document in scan_raw_dir(RAW):
        pages = load_pdf(document.path)
        body, _ = split_toc_pages(clean_pages(pages))
        result[document.path.name] = chunk_by_article(
            body,
            {
                "source": document.path.name,
                "code": document.path.stem,
                "url": document.url or "",
            },
        )
    return result
