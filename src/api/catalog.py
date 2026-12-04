"""Catalogue des codes disponibles pour l'API."""

from __future__ import annotations

import json
from pathlib import Path

from api.schemas import CodeInfo

_CODE_SPECS = (
    (
        "COCC.pdf",
        "cocc",
        "Code des obligations civiles et commerciales",
        "en_vigueur",
        102,
    ),
    (
        "CODE-DE-LA-FAMILLE.pdf",
        "code-de-la-famille",
        "Code de la famille",
        "en_vigueur",
        109,
    ),
    (
        "Code_electoral_partie_legislative.pdf",
        "code-electoral",
        "Code électoral (partie législative)",
        "en_vigueur",
        115,
    ),
    (
        "avant-projet-acte-uniforme-ohada-droit-du-travail.pdf",
        "ohada-droit-du-travail",
        "Avant-projet OHADA droit du travail",
        "projet",
        67,
    ),
    (
        "codedutravail.pdf",
        "code-du-travail",
        "Code du travail",
        "en_vigueur",
        78,
    ),
    (
        "codepenal.pdf",
        "code-penal",
        "Code pénal",
        "en_vigueur",
        108,
    ),
)


def load_catalog(
    state_path: str | Path = "data/processed/ingestion_state.json",
) -> list[CodeInfo]:
    chunks_by_document: dict[str, int] = {}
    path = Path(state_path)
    if path.exists():
        raw = json.loads(path.read_text(encoding="utf-8"))
        chunks_by_document = {
            key: int(value.get("chunks", 0))
            for key, value in raw.items()
            if isinstance(value, dict)
        }

    return [
        CodeInfo(
            document_id=document_id,
            title=title,
            statut=statut,
            pages=pages,
            chunks=chunks_by_document.get(filename, 0),
        )
        for filename, document_id, title, statut, pages in _CODE_SPECS
    ]
