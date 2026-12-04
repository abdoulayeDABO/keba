"""Évaluation des réponses (couverture des citations, RAGAS)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

_CITATION_RE = re.compile(r"\[(\d+)\]")


@dataclass(frozen=True, slots=True)
class AnswerEvalResult:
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


def evaluate_with_ragas(
    questions: list[str],
    answers: list[str],
    contexts: list[list[str]],
    ground_truths: list[str] | None = None,
) -> dict[str, Any]:
    """Évalue fidélité/pertinence via RAGAS (dépendance optionnelle)."""
    try:
        from ragas import evaluate
        from ragas.metrics import answer_relevancy, faithfulness
    except ImportError as exc:
        raise RuntimeError("Le paquet 'ragas' est requis : pip install ragas") from exc

    dataset = {
        "question": questions,
        "answer": answers,
        "contexts": contexts,
    }
    if ground_truths is not None:
        dataset["ground_truth"] = ground_truths
    return dict(evaluate(dataset, metrics=[faithfulness, answer_relevancy]))
