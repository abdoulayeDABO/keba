"""Nettoyage et découpage brut des documents."""

from __future__ import annotations

import re

from ingestion.loader import PageText

_WHITESPACE_RE = re.compile(r"[ \t]+")
_BLANK_LINES_RE = re.compile(r"\n{3,}")


def normalize_text(text: str) -> str:
    """Normalise les fins de ligne et les espaces sans casser les paragraphes."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    normalized = "\n".join(_WHITESPACE_RE.sub(" ", line).rstrip() for line in normalized.split("\n"))
    return _BLANK_LINES_RE.sub("\n\n", normalized).strip()


def split_pages(pages: list[PageText]) -> list[PageText]:
    """Applique la normalisation à chaque page en conservant la pagination."""
    return [PageText(page_number=page.page_number, text=normalize_text(page.text)) for page in pages]
