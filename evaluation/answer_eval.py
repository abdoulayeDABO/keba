"""Évaluation des réponses (couverture des citations, RAGAS)."""

from __future__ import annotations

import re
from dataclasses import dataclass

_CITATION_RE = re.compile(r"\[(\d+)\]")


@dataclass(frozen=True, slots=True)
class AnswerEvalResult:
    """Résultat d'évaluation d'une réponse (fidélité, pertinence, citations)."""
    faithfulness: float
    answer_relevancy: float
    citation_coverage: float


def citation_coverage(answer: str, n_sources: int) -> float:
    """Part des sources réellement citées dans la réponse."""
    if n_sources <= 0:
        return 0.0
    cited = {int(match) for match in _CITATION_RE.findall(answer)}
    valid = {index for index in cited if 1 <= index <= n_sources}
    return len(valid) / n_sources
