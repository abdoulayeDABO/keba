"""Nettoyage des pages extraites et détection des sommaires."""

from __future__ import annotations

import re
from collections import Counter

from ingestion.loader import PageText
from ingestion.splitter import normalize_text

PAGE_MARKER_RE = re.compile(r"\bpage\s+\d+\s*/\s*\d+\b", re.IGNORECASE)
COPYRIGHT_RE = re.compile(
    r"(?:©|copyright|tous droits réservés|all rights reserved)", re.IGNORECASE
)
HYPHENATION_RE = re.compile(r"(\w)-\n([a-zà-ÿ])")
DOT_LEADER_RE = re.compile(r"\.{4,}")
TOC_HEADINGS = {"sommaire", "table des matieres", "table des matières", "sommaire general"}


def fix_hyphenation(text: str) -> str:
    """Recolle les mots coupés par un tiret en fin de ligne."""
    return HYPHENATION_RE.sub(r"\1\2", text)


def remove_page_markers(text: str) -> str:
    """Supprime les marqueurs de pagination du type « page 3/12 »."""
    return PAGE_MARKER_RE.sub("", text)


def remove_copyright_lines(text: str) -> str:
    """Retire les lignes contenant une mention de droits d'auteur."""
    return "\n".join(
        line for line in text.splitlines() if not COPYRIGHT_RE.search(line)
    )


def clean_page_text(text: str) -> str:
    """Nettoie le texte d'une page : césures, pagination, copyright, espaces."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    normalized = fix_hyphenation(normalized)
    normalized = remove_page_markers(normalized)
    normalized = remove_copyright_lines(normalized)
    return normalize_text(normalized)


def repeated_lines(
    pages: list[PageText],
    *,
    min_pages: int = 3,
    ratio: float = 0.5,
) -> set[str]:
    """Repère les en-têtes/pieds répétés sur une large partie du document."""
    if not pages:
        return set()

    counts: Counter[str] = Counter()
    for page in pages:
        unique_lines = {
            normalize_text(line)
            for line in page.text.splitlines()
            if line.strip()
        }
        counts.update(unique_lines)

    threshold = max(min_pages, int(len(pages) * ratio))
    return {
        line
        for line, count in counts.items()
        if count >= threshold and len(line) > 3
    }


def clean_pages(
    pages: list[PageText],
    *,
    remove_repeated: bool = True,
    min_pages: int = 3,
    ratio: float = 0.5,
) -> list[PageText]:
    """Nettoie chaque page et retire les lignes répétées du document."""
    repeated = (
        repeated_lines(pages, min_pages=min_pages, ratio=ratio)
        if remove_repeated
        else set()
    )
    cleaned: list[PageText] = []
    for page in pages:
        kept = [
            line
            for line in page.text.splitlines()
            if normalize_text(line) not in repeated
        ]
        cleaned.append(
            PageText(
                page_number=page.page_number,
                text=clean_page_text("\n".join(kept)),
                printed_page=page.printed_page,
            )
        )
    return cleaned


def is_toc_page(text: str) -> bool:
    """Indique si une page ressemble à un sommaire (titre ou points de suite)."""
    lines = [line.strip().lower() for line in text.splitlines() if line.strip()]
    if any(line in TOC_HEADINGS for line in lines):
        return True
    return sum(1 for line in lines if DOT_LEADER_RE.search(line)) >= 5


def split_toc_pages(pages: list[PageText]) -> tuple[list[PageText], list[PageText]]:
    """Sépare les pages de sommaire des pages de contenu."""
    body: list[PageText] = []
    toc: list[PageText] = []
    for page in pages:
        (toc if is_toc_page(page.text) else body).append(page)
    return body, toc
