from __future__ import annotations

from pathlib import Path

from ingestion.state import IngestionState, is_unchanged, load_state, save_state


def test_state_roundtrip(tmp_path: Path) -> None:
    """Vérifie la sauvegarde, le rechargement et la détection d'état inchangé."""
    path = tmp_path / "ingestion_state.json"
    states = {
        "COCC.pdf": IngestionState(
            document_id="COCC.pdf",
            sha256="abc",
            status="done",
            articles=922,
            chunks=926,
        )
    }

    save_state(path, states)
    loaded = load_state(path)

    assert loaded == states
    assert is_unchanged(loaded, "COCC.pdf", "abc")
    assert not is_unchanged(loaded, "COCC.pdf", "def")
    assert not is_unchanged(loaded, "absent.pdf", "abc")


def test_missing_state_is_empty(tmp_path: Path) -> None:
    """Vérifie qu'un fichier d'état absent est chargé comme un dictionnaire vide."""
    assert load_state(tmp_path / "absent.json") == {}
