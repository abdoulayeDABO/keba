"""Évaluation du retrieval et des réponses."""

from evaluation.answer_eval import AnswerEvalResult, citation_coverage
from evaluation.retrieval_eval import hit_at_k, ndcg_at_k, reciprocal_rank
from evaluation.runner import (
    EvalReportData,
    evaluate,
    load_dataset,
    percentile,
    render_markdown,
    save_report,
)

__all__ = [
    "AnswerEvalResult",
    "EvalReportData",
    "citation_coverage",
    "evaluate",
    "hit_at_k",
    "load_dataset",
    "ndcg_at_k",
    "percentile",
    "reciprocal_rank",
    "render_markdown",
    "save_report",
]
