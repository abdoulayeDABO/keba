"""État d'ingestion local pour éviter de recalculer les documents inchangés."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True, slots=True)
class IngestionState:
    """État d'ingestion d'un document (empreinte, statut, compteurs)."""
    document_id: str
    sha256: str
    status: str = "done"
    articles: int = 0
    chunks: int = 0


def load_state(path: str | Path) -> dict[str, IngestionState]:
    """Charge l'état d'ingestion depuis un fichier JSON, ou {} si absent."""
    state_path = Path(path)
    if not state_path.exists():
        return {}

    raw: Any = json.loads(state_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"État d'ingestion invalide : {state_path}")  # noqa: TRY004
    return {key: IngestionState(**value) for key, value in raw.items()}


def save_state(path: str | Path, states: dict[str, IngestionState]) -> None:
    """Écrit l'état d'ingestion au format JSON, en créant le dossier parent."""
    state_path = Path(path)
    state_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {key: asdict(value) for key, value in states.items()}
    state_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def is_unchanged(
    states: dict[str, IngestionState],
    document_id: str,
    sha256: str,
) -> bool:
    """Indique si un document est déjà ingéré avec la même empreinte."""
    state = states.get(document_id)
    return state is not None and state.sha256 == sha256 and state.status == "done"
