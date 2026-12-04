"""Chargement et nettoyage des documents bruts."""

from ingestion.cleaner import (
    clean_page_text,
    clean_pages,
    is_toc_page,
    repeated_lines,
    split_toc_pages,
)
from ingestion.loader import (
    DocumentLoadError,
    DocumentSource,
    PageText,
    SourceEntry,
    detect_printed_page,
    load_document,
    load_pdf,
    load_text,
    read_sources,
    scan_raw_dir,
    sha256_file,
)
from ingestion.splitter import normalize_text, split_pages

__all__ = [
    "DocumentLoadError",
    "DocumentSource",
    "PageText",
    "SourceEntry",
    "clean_page_text",
    "clean_pages",
    "detect_printed_page",
    "is_toc_page",
    "load_document",
    "load_pdf",
    "load_text",
    "normalize_text",
    "read_sources",
    "repeated_lines",
    "scan_raw_dir",
    "sha256_file",
    "split_pages",
    "split_toc_pages",
]
