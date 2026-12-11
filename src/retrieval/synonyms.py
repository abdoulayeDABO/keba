"""Expansion des acronymes et synonymes juridiques sénégalais."""

from __future__ import annotations

import re

SYNONYMS: dict[str, str] = {
    "CDT": "Code du travail",
    "COCC": "Code des obligations civiles et commerciales",
    "CENA": "Code électoral",
    "OHADA": "Organisation pour l'harmonisation en Afrique du droit des affaires",
    "CP": "Code pénal",
    "CF": "Code de la famille",
    "CSS": "Code de la sécurité sociale",
}

_PATTERNS = [
    (re.compile(rf"\b{re.escape(alias)}\b", re.IGNORECASE), expansion)
    for alias, expansion in SYNONYMS.items()
]


def expand_query(query: str) -> str:
    """Ajoute les développements des acronymes présents dans la requête."""
    additions: list[str] = []
    normalized_query = query.lower()
    for pattern, expansion in _PATTERNS:
        if (
            pattern.search(query)
            and expansion.lower() not in normalized_query
            and expansion not in additions
        ):
            additions.append(expansion)
    if not additions:
        return query
    return f"{query} ({'; '.join(additions)})"
