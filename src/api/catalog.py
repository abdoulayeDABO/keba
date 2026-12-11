"""Catalogue des codes disponibles pour l'API."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from api.schemas import CodeInfo

CODE_ALIASES: dict[str, tuple[str, ...]] = {
    "cocc": ("COCC", "cocc"),
    "code-de-la-famille": ("CODE-DE-LA-FAMILLE", "code-de-la-famille"),
    "code-electoral": (
        "Code_electoral_partie_legislative",
        "code-electoral",
    ),
    "ohada-droit-du-travail": (
        "avant-projet-acte-uniforme-ohada-droit-du-travail",
        "ohada-droit-du-travail",
    ),
    "code-du-travail": ("codedutravail", "code-du-travail"),
    "code-penal": ("codepenal", "code-penal"),
}


def code_filter_values(document_ids: list[str]) -> list[str]:
    """Retourne les valeurs de filtre correspondant aux identifiants de codes, alias compris."""
    values: list[str] = []
    for document_id in document_ids:
        for alias in CODE_ALIASES.get(document_id, (document_id,)):
            if alias not in values:
                values.append(alias)
    return values


_CODE_SPECS: tuple[
    tuple[str, str, str, Literal["en_vigueur", "projet"], int], ...
] = (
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
    """Charge le catalogue des codes avec le nombre de chunks issu de l'état d'ingestion."""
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
