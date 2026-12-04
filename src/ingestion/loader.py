"""Chargement des PDF et fichiers texte."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


class DocumentLoadError(RuntimeError):
    """Erreur de chargement d'un document."""


@dataclass(frozen=True, slots=True)
class PageText:
    page_number: int
    text: str


def load_pdf(path: str | Path) -> list[PageText]:
    """Extrait le texte page par page via PyMuPDF."""
    try:
        import fitz
    except ImportError as exc:
        raise DocumentLoadError(
            "PyMuPDF est requis pour lire les PDF : pip install pymupdf"
        ) from exc

    pdf_path = Path(path)
    if not pdf_path.exists():
        raise DocumentLoadError(f"Fichier introuvable : {pdf_path}")

    try:
        with fitz.open(pdf_path) as document:
            return [
                PageText(page_number=index + 1, text=page.get_text("text"))
                for index, page in enumerate(document)
            ]
    except Exception as exc:  # noqa: BLE001 - erreur remontée avec contexte
        raise DocumentLoadError(f"Lecture PDF impossible : {pdf_path}") from exc


def load_text(path: str | Path) -> list[PageText]:
    """Charge un fichier texte en une seule page logique."""
    text_path = Path(path)
    if not text_path.exists():
        raise DocumentLoadError(f"Fichier introuvable : {text_path}")
    return [PageText(page_number=1, text=text_path.read_text(encoding="utf-8"))]
