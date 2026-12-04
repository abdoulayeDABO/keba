from __future__ import annotations

import importlib.util
import shutil
from pathlib import Path

import pytest

from chunking.chunker import ArticleChunk, chunk_by_article
from ingestion.cleaner import clean_pages, split_toc_pages
from ingestion.loader import load_pdf, scan_raw_dir

RAW = Path(__file__).resolve().parents[2] / "data" / "raw"

EXPECTED_ARTICLES = {
    "COCC.pdf": 922,
    "CODE-DE-LA-FAMILLE.pdf": 852,
    "Code_electoral_partie_legislative.pdf": 355,
    "avant-projet-acte-uniforme-ohada-droit-du-travail.pdf": 283,
    "codedutravail.pdf": 288,
    "codepenal.pdf": 530,
}


def _engine_available() -> bool:
    return (
        importlib.util.find_spec("fitz") is not None
        or shutil.which("pdftotext") is not None
    )


pytestmark = [
    pytest.mark.skipif(not RAW.exists(), reason="corpus local absent"),
    pytest.mark.skipif(not _engine_available(), reason="aucun extracteur PDF disponible"),
]


@pytest.fixture(scope="module")
def corpus_chunks() -> dict[str, list[ArticleChunk]]:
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


def test_article_counts_match_audit(corpus_chunks: dict[str, list[ArticleChunk]]) -> None:
    for filename, expected in EXPECTED_ARTICLES.items():
        chunks = corpus_chunks[filename]
        assert len({chunk.parent_id for chunk in chunks}) == expected


def test_cocc_au_dcg_variants(corpus_chunks: dict[str, list[ArticleChunk]]) -> None:
    references = {
        chunk.parent_id for chunk in corpus_chunks["COCC.pdf"] if chunk.reference == "AU/DCG"
    }

    assert len(references) == 196


def test_penal_sub_articles(corpus_chunks: dict[str, list[ArticleChunk]]) -> None:
    sub_articles = {
        chunk.article
        for chunk in corpus_chunks["codepenal.pdf"]
        if chunk.article.startswith("431-")
    }

    assert len(sub_articles) == 65
    assert "431-1" in sub_articles
    assert "431-65" in sub_articles


def test_ohada_article_86_occurrences(
    corpus_chunks: dict[str, list[ArticleChunk]],
) -> None:
    occurrences = [
        chunk.occurrence
        for chunk in corpus_chunks["avant-projet-acte-uniforme-ohada-droit-du-travail.pdf"]
        if chunk.article == "86"
    ]

    assert occurrences == [1, 2]
