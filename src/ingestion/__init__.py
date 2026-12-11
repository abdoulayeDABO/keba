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
from ingestion.state import IngestionState, is_unchanged, load_state, save_state

__all__ = [
    "DocumentLoadError",
    "DocumentSource",
    "IngestionState",
    "PageText",
    "SourceEntry",
    "clean_page_text",
    "clean_pages",
    "detect_printed_page",
    "is_toc_page",
    "is_unchanged",
    "load_document",
    "load_pdf",
    "load_state",
    "load_text",
    "normalize_text",
    "read_sources",
    "repeated_lines",
    "save_state",
    "scan_raw_dir",
    "sha256_file",
    "split_pages",
    "split_toc_pages",
]
