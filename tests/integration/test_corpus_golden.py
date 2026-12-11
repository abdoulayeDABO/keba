from __future__ import annotations

import importlib.util
import shutil
from pathlib import Path

import pytest

from chunking.chunker import ArticleChunk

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
    """Indique si un extracteur PDF (PyMuPDF ou pdftotext) est disponible."""
    return (
        importlib.util.find_spec("fitz") is not None
        or shutil.which("pdftotext") is not None
    )


pytestmark = [
    pytest.mark.skipif(not RAW.exists(), reason="corpus local absent"),
    pytest.mark.skipif(not _engine_available(), reason="aucun extracteur PDF disponible"),
]


def test_article_counts_match_audit(corpus_chunks: dict[str, list[ArticleChunk]]) -> None:
    """Vérifie que le nombre d'articles de chaque document correspond à l'audit."""
    for filename, expected in EXPECTED_ARTICLES.items():
        chunks = corpus_chunks[filename]
        articles = {
            chunk.parent_id for chunk in chunks if chunk.chunk_type == "article"
        }
        assert len(articles) == expected


def test_cocc_au_dcg_variants(corpus_chunks: dict[str, list[ArticleChunk]]) -> None:
    """Vérifie le nombre de variantes de référence AU/DCG détectées dans le COCC."""
    references = {
        chunk.parent_id for chunk in corpus_chunks["COCC.pdf"] if chunk.reference == "AU/DCG"
    }

    assert len(references) == 196


def test_penal_sub_articles(corpus_chunks: dict[str, list[ArticleChunk]]) -> None:
    """Vérifie le nombre et les bornes des sous-articles 431-x du code pénal."""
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
    """Vérifie que l'article 86 OHADA est détecté à ses deux occurrences."""
    occurrences = [
        chunk.occurrence
        for chunk in corpus_chunks["avant-projet-acte-uniforme-ohada-droit-du-travail.pdf"]
        if chunk.article == "86"
    ]

    assert occurrences == [1, 2]
