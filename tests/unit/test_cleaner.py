from __future__ import annotations

from ingestion.cleaner import (
    clean_page_text,
    clean_pages,
    is_toc_page,
    repeated_lines,
    split_toc_pages,
)
from ingestion.loader import PageText


def test_clean_page_text_fixes_hyphenation_and_markers() -> None:
    """Vérifie la correction des coupures de mots et la suppression des marqueurs."""
    text = "consti-\ntution\npage 1/10\n© 2024"

    assert clean_page_text(text) == "constitution"


def test_clean_page_text_keeps_uppercase_heading_on_its_own_line() -> None:
    """Vérifie qu'un titre en majuscules reste sur sa propre ligne."""
    text = "au moment du jugement-\nArticle 155\nContenu."

    lines = clean_page_text(text).splitlines()

    assert "Article 155" in lines


def test_toc_detection_ignores_false_positives() -> None:
    """Vérifie que les mentions ambiguës ne sont pas prises pour un sommaire."""
    assert is_toc_page("contrôle sommaire") is False
    assert is_toc_page("sommaires, d'enlèvement") is False


def test_toc_detection_matches_heading_and_dot_leaders() -> None:
    """Vérifie la détection d'un sommaire par son titre ou ses points de conduite."""
    assert is_toc_page("Sommaire") is True
    dots = "\n".join(f"Article {index} .... {index}" for index in range(1, 6))
    assert is_toc_page(dots) is True


def test_repeated_lines_detects_header() -> None:
    """Vérifie la détection des lignes répétées servant d'en-tête."""
    pages = [
        PageText(1, "Code du travail\nArticle 1\nTexte A"),
        PageText(2, "Code du travail\nArticle 2\nTexte B"),
        PageText(3, "Code du travail\nArticle 3\nTexte C"),
    ]

    assert "Code du travail" in repeated_lines(pages, min_pages=3, ratio=0.5)


def test_clean_pages_removes_repeated_header_and_keeps_printed_page() -> None:
    """Vérifie la suppression de l'en-tête répété et la conservation du numéro imprimé."""
    pages = [
        PageText(1, "Code du travail\nArticle 1\nTexte A", printed_page=10),
        PageText(2, "Code du travail\nArticle 2\nTexte B", printed_page=11),
        PageText(3, "Code du travail\nArticle 3\nTexte C", printed_page=12),
    ]

    cleaned = clean_pages(pages)

    assert all("Code du travail" not in page.text for page in cleaned)
    assert cleaned[0].printed_page == 10


def test_split_toc_pages() -> None:
    """Vérifie la séparation des pages de sommaire et de corps."""
    pages = [
        PageText(1, "Sommaire"),
        PageText(2, "Article 1\nTexte"),
    ]

    body, toc = split_toc_pages(pages)

    assert [page.page_number for page in body] == [2]
    assert [page.page_number for page in toc] == [1]
