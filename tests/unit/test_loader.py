from __future__ import annotations

from pathlib import Path

from ingestion.loader import (
    detect_printed_page,
    read_sources,
    scan_raw_dir,
    sha256_file,
)


def test_read_sources_extracts_urls(tmp_path: Path) -> None:
    """Vérifie l'extraction des URL et des noms de fichiers depuis les sources."""
    sources = tmp_path / "sources.txt"
    sources.write_text(
        "# commentaire\n"
        "https://example.sn/COCC.pdf\n"
        "https://example.sn/codepenal.pdf https://example.sn/codedutravail.pdf\n",
        encoding="utf-8",
    )

    entries = read_sources(sources)

    assert [entry.filename for entry in entries] == [
        "COCC.pdf",
        "codepenal.pdf",
        "codedutravail.pdf",
    ]


def test_sha256_file_is_stable(tmp_path: Path) -> None:
    """Vérifie la stabilité et le format du hachage SHA-256 d'un fichier."""
    document = tmp_path / "document.pdf"
    document.write_bytes(b"keba")

    assert sha256_file(document) == sha256_file(document)
    assert len(sha256_file(document)) == 64


def test_detect_printed_page_from_marker() -> None:
    """Vérifie la détection du numéro de page via un marqueur explicite."""
    assert detect_printed_page("Texte\npage 12/102\n") == 12


def test_detect_printed_page_from_standalone_number() -> None:
    """Vérifie la détection du numéro de page isolé sur sa ligne."""
    assert detect_printed_page("Titre\n\n42\n\nTexte") == 42


def test_detect_printed_page_absent() -> None:
    """Vérifie l'absence de numéro de page détecté."""
    assert detect_printed_page("Aucun numéro de page ici") is None


def test_scan_raw_dir_matches_source_url(tmp_path: Path) -> None:
    """Vérifie l'association des fichiers bruts à leur URL source."""
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "COCC.pdf").write_bytes(b"%PDF-1.4")
    (raw / "sources.txt").write_text(
        "https://example.sn/COCC.pdf\n", encoding="utf-8"
    )

    documents = scan_raw_dir(raw)

    assert len(documents) == 1
    assert documents[0].filename == "COCC.pdf"
    assert documents[0].url == "https://example.sn/COCC.pdf"
    assert len(documents[0].sha256) == 64
