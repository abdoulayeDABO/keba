"""Chargement des PDF, scan du corpus et calcul des empreintes."""

from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

ExtractionEngine = Literal["auto", "pymupdf", "pdftotext"]

PRINTED_PAGE_RE = re.compile(r"\bpage\s+(\d+)\s*/\s*(\d+)\b", re.IGNORECASE)
STANDALONE_NUM_RE = re.compile(r"^\s*(\d{1,3})\s*$")
URL_RE = re.compile(r"https?://\S+")


class DocumentLoadError(RuntimeError):
    """Erreur de chargement d'un document."""


@dataclass(frozen=True, slots=True)
class PageText:
    """Texte extrait d'une page avec ses numéros de page."""
    page_number: int
    text: str
    printed_page: int | None = None


@dataclass(frozen=True, slots=True)
class SourceEntry:
    """Entrée de source reliant une URL au nom de fichier attendu."""
    url: str
    filename: str


@dataclass(frozen=True, slots=True)
class DocumentSource:
    """Document source avec son chemin, son empreinte et son origine."""
    path: Path
    sha256: str
    url: str | None = None
    filename: str | None = None


def _filename_from_url(url: str) -> str:
    """Extrait le nom de fichier de l'URL, ou un nom par défaut."""
    name = url.split("?", 1)[0].rstrip("/").rsplit("/", 1)[-1]
    return name or "document.pdf"


def read_sources(path: str | Path) -> list[SourceEntry]:
    """Lit `sources.txt` et associe chaque URL au nom de fichier attendu."""
    sources_path = Path(path)
    if not sources_path.exists():
        raise DocumentLoadError(f"Fichier de sources introuvable : {sources_path}")

    entries: list[SourceEntry] = []
    for raw_line in sources_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        for match in URL_RE.finditer(line):
            url = match.group(0).rstrip(".,;)")
            entries.append(SourceEntry(url=url, filename=_filename_from_url(url)))
    return entries


def sha256_file(path: str | Path, chunk_size: int = 1024 * 1024) -> str:
    """Calcule l'empreinte SHA-256 d'un fichier par blocs."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(chunk_size), b""):
            digest.update(block)
    return digest.hexdigest()


def scan_raw_dir(
    raw_dir: str | Path,
    sources_path: str | Path | None = None,
) -> list[DocumentSource]:
    """Scanne les PDF et associe URL, nom de fichier et SHA-256."""
    directory = Path(raw_dir)
    if not directory.exists():
        raise DocumentLoadError(f"Dossier introuvable : {directory}")

    default_sources = directory / "sources.txt"
    resolved_sources = Path(sources_path) if sources_path is not None else default_sources
    entries = read_sources(resolved_sources) if resolved_sources.exists() else []
    url_by_filename = {entry.filename: entry.url for entry in entries}

    documents: list[DocumentSource] = []
    for pdf in sorted(directory.glob("*.pdf")):
        documents.append(
            DocumentSource(
                path=pdf,
                sha256=sha256_file(pdf),
                url=url_by_filename.get(pdf.name),
                filename=pdf.name,
            )
        )
    return documents


def detect_printed_page(text: str) -> int | None:
    """Détecte le numéro de page imprimé (ex. `page 12/102` ou numéro isolé)."""
    match = PRINTED_PAGE_RE.search(text)
    if match:
        return int(match.group(1))

    lines = [line for line in text.splitlines() if line.strip()]
    candidates: list[int] = []
    for line in lines[:6] + lines[-6:]:
        standalone = STANDALONE_NUM_RE.match(line)
        if standalone:
            candidates.append(int(standalone.group(1)))
    return candidates[-1] if candidates else None


def _pages_from_text(text: str) -> list[PageText]:
    """Découpe un texte en pages sur les séparateurs de saut de page."""
    raw_pages = text.split("\f")
    if raw_pages and not raw_pages[-1].strip():
        raw_pages = raw_pages[:-1]
    return [
        PageText(
            page_number=index,
            text=page,
            printed_page=detect_printed_page(page),
        )
        for index, page in enumerate(raw_pages, start=1)
    ]


def _load_with_pymupdf(path: Path) -> list[PageText]:
    """Extrait le texte page par page avec PyMuPDF."""
    try:
        import fitz
    except ImportError as exc:
        raise DocumentLoadError("PyMuPDF indisponible : pip install pymupdf") from exc

    try:
        with fitz.open(path) as document:
            pages: list[PageText] = []
            for index, page in enumerate(document, start=1):
                text = page.get_text("text")
                pages.append(
                    PageText(
                        page_number=index,
                        text=text,
                        printed_page=detect_printed_page(text),
                    )
                )
            return pages
    except Exception as exc:
        raise DocumentLoadError(f"Lecture PyMuPDF impossible : {path}") from exc


def _load_with_pdftotext(path: Path) -> list[PageText]:
    """Extrait le texte page par page via l'outil `pdftotext`."""
    if shutil.which("pdftotext") is None:
        raise DocumentLoadError(
            "pdftotext introuvable : installer poppler-utils ou PyMuPDF."
        )
    process = subprocess.run(
        ["pdftotext", "-raw", "-enc", "UTF-8", str(path), "-"],
        capture_output=True,
        check=False,
    )
    if process.returncode != 0:
        message = process.stderr.decode("utf-8", errors="replace").strip()
        raise DocumentLoadError(f"Échec pdftotext sur {path} : {message}")
    return _pages_from_text(process.stdout.decode("utf-8", errors="replace"))


def load_pdf(path: str | Path, *, engine: ExtractionEngine = "auto") -> list[PageText]:
    """Extrait le texte page par page.

    `auto` tente PyMuPDF puis bascule sur `pdftotext` si PyMuPDF est absent.
    """
    pdf_path = Path(path)
    if not pdf_path.exists():
        raise DocumentLoadError(f"Fichier introuvable : {pdf_path}")

    if engine == "pymupdf":
        return _load_with_pymupdf(pdf_path)
    if engine == "pdftotext":
        return _load_with_pdftotext(pdf_path)

    try:
        return _load_with_pymupdf(pdf_path)
    except DocumentLoadError as pymupdf_error:
        try:
            return _load_with_pdftotext(pdf_path)
        except DocumentLoadError as pdftotext_error:
            raise DocumentLoadError(
                f"Extraction impossible pour {pdf_path} "
                f"(PyMuPDF: {pymupdf_error}; pdftotext: {pdftotext_error})"
            ) from pdftotext_error


def load_text(path: str | Path) -> list[PageText]:
    """Charge un fichier texte en une seule page logique."""
    text_path = Path(path)
    if not text_path.exists():
        raise DocumentLoadError(f"Fichier introuvable : {text_path}")
    return [PageText(page_number=1, text=text_path.read_text(encoding="utf-8"))]


def load_document(path: str | Path, *, engine: ExtractionEngine = "auto") -> list[PageText]:
    """Charge un document PDF, texte ou Markdown en pages."""
    document_path = Path(path)
    if document_path.suffix.lower() == ".pdf":
        return load_pdf(document_path, engine=engine)
    if document_path.suffix.lower() in {".txt", ".md"}:
        return load_text(document_path)
    raise DocumentLoadError(f"Format non supporté : {document_path.suffix}")
