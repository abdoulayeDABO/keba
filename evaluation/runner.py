"""Exécution de l'évaluation : retrieval, latence et rapport horodaté."""

from __future__ import annotations

import json
import statistics
import time
import uuid
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from evaluation.answer_eval import citation_coverage
from evaluation.retrieval_eval import hit_at_k, ndcg_at_k, reciprocal_rank

SearchFn = Callable[[str], list[str]]

DEFAULT_K = (1, 3, 5, 10)


@dataclass(frozen=True, slots=True)
class EvalReportData:
    """Rapport d'évaluation contenant les métriques de retrieval et de latence."""
    run_id: str
    created_at: str
    dataset: str
    retriever: str
    size: int
    k: list[int]
    hit_at_k: dict[str, float]
    mrr: float
    ndcg_at_k: dict[str, float]
    latency_p50_ms: float
    latency_p95_ms: float
    citation_coverage: float | None = None
    failures: list[dict[str, Any]] = field(default_factory=list)
    config_snapshot: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Convertit le rapport en dictionnaire sérialisable."""
        return asdict(self)


def load_dataset(path: str | Path) -> list[dict[str, Any]]:
    """Charge un jeu d'évaluation JSONL et retourne ses lignes."""
    dataset_path = Path(path)
    if not dataset_path.exists():
        raise FileNotFoundError(f"Jeu d'évaluation introuvable : {dataset_path}")
    rows: list[dict[str, Any]] = []
    for number, line in enumerate(
        dataset_path.read_text(encoding="utf-8").splitlines(), start=1
    ):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"Ligne {number} invalide dans {dataset_path} : {exc}"
            ) from exc
    return rows


def percentile(values: Sequence[float], pct: float) -> float:
    """Percentile par rang le plus proche (0-100)."""
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    rank = max(0, min(len(ordered) - 1, round((pct / 100.0) * (len(ordered) - 1))))
    return float(ordered[rank])


def _retrieved_for(
    row: dict[str, Any],
    search: SearchFn | None,
) -> tuple[list[str], float]:
    """Retourne les documents récupérés pour une ligne et sa latence en ms."""
    if search is None:
        return [str(item) for item in row.get("retrieved", [])], 0.0
    started_at = time.perf_counter()
    retrieved = search(str(row.get("question", "")))
    elapsed_ms = (time.perf_counter() - started_at) * 1000.0
    return [str(item) for item in retrieved], elapsed_ms


def evaluate(
    rows: Sequence[dict[str, Any]],
    *,
    search: SearchFn | None = None,
    retriever: str = "precomputed",
    ks: Sequence[int] = DEFAULT_K,
    dataset: str = "evaluation/dataset.jsonl",
    config_snapshot: dict[str, Any] | None = None,
) -> EvalReportData:
    """Évalue les résultats de retrieval d'un jeu de questions et produit un rapport."""
    if not rows:
        raise ValueError("Jeu d'évaluation vide.")

    retrieved_by_row: list[list[str]] = []
    latencies: list[float] = []
    coverage: list[float] = []
    failures: list[dict[str, Any]] = []

    for row in rows:
        relevant = [str(item) for item in row.get("relevant", [])]
        retrieved, elapsed_ms = _retrieved_for(row, search)
        retrieved_by_row.append(retrieved)
        if search is not None:
            latencies.append(elapsed_ms)

        if not any(item in set(relevant) for item in retrieved):
            failures.append(
                {
                    "id": row.get("id"),
                    "question": row.get("question"),
                    "relevant": relevant,
                    "retrieved": retrieved[:5],
                }
            )

        if row.get("answer") is not None and row.get("n_sources") is not None:
            coverage.append(
                citation_coverage(str(row["answer"]), int(row["n_sources"]))
            )

    hit_values: dict[str, float] = {}
    ndcg_values: dict[str, float] = {}
    for k in ks:
        hits = [
            hit_at_k(row.get("relevant", []), retrieved, k)
            for row, retrieved in zip(rows, retrieved_by_row, strict=True)
        ]
        ndcg = [
            ndcg_at_k(row.get("relevant", []), retrieved, k)
            for row, retrieved in zip(rows, retrieved_by_row, strict=True)
        ]
        hit_values[str(k)] = sum(hits) / len(hits)
        ndcg_values[str(k)] = sum(ndcg) / len(ndcg)

    mrr_values = [
        reciprocal_rank(row.get("relevant", []), retrieved)
        for row, retrieved in zip(rows, retrieved_by_row, strict=True)
    ]

    return EvalReportData(
        run_id=str(uuid.uuid4()),
        created_at=datetime.now(UTC).isoformat(),
        dataset=dataset,
        retriever=retriever,
        size=len(rows),
        k=list(ks),
        hit_at_k=hit_values,
        mrr=sum(mrr_values) / len(mrr_values),
        ndcg_at_k=ndcg_values,
        latency_p50_ms=percentile(latencies, 50),
        latency_p95_ms=percentile(latencies, 95),
        citation_coverage=sum(coverage) / len(coverage) if coverage else None,
        failures=failures,
        config_snapshot={
            "mean_latency_ms": statistics.fmean(latencies) if latencies else 0.0,
            **(config_snapshot or {}),
        },
    )


def render_markdown(report: EvalReportData) -> str:
    """Génère la représentation Markdown d'un rapport d'évaluation."""
    lines = [
        f"# Rapport d'évaluation — {report.created_at}",
        "",
        f"- Run : `{report.run_id}`",
        f"- Jeu : `{report.dataset}` ({report.size} questions)",
        f"- Retriever : `{report.retriever}`",
        (
            f"- Latence p50 / p95 : {report.latency_p50_ms:.1f} ms / "
            f"{report.latency_p95_ms:.1f} ms"
        ),
        "",
        "## Retrieval",
        "",
        "| k | Hit@k | NDCG@k |",
        "|---|-------|--------|",
    ]
    for k in report.k:
        key = str(k)
        lines.append(
            f"| {k} | {report.hit_at_k.get(key, 0.0):.3f} | "
            f"{report.ndcg_at_k.get(key, 0.0):.3f} |"
        )
    lines += ["", f"**MRR** : {report.mrr:.3f}", ""]

    if report.citation_coverage is not None:
        lines += [
            f"**Couverture des citations** : {report.citation_coverage:.3f}",
            "",
        ]

    thresholds = []
    hit5 = report.hit_at_k.get("5")
    if hit5 is not None:
        thresholds.append(("Hit@5 ≥ 0.90", hit5 >= 0.90, hit5))
    if report.citation_coverage is not None:
        thresholds.append(
            ("Citations ≥ 0.95", report.citation_coverage >= 0.95, report.citation_coverage)
        )
    if thresholds:
        lines += ["## Seuils", "", "| Seuil | Valeur | Statut |", "|---|---|---|"]
        for label, passed, value in thresholds:
            lines.append(f"| {label} | {value:.3f} | {'OK' if passed else 'KO'} |")
        lines.append("")

    if report.failures:
        lines += ["## Échecs de retrieval", ""]
        for failure in report.failures:
            lines.append(
                f"- `{failure.get('id')}` — {failure.get('question')} "
                f"(attendu : {failure.get('relevant')}, obtenu : "
                f"{failure.get('retrieved')})"
            )
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def save_report(report: EvalReportData, out_dir: str | Path) -> tuple[Path, Path]:
    """Écrit le rapport en JSON et Markdown et retourne les chemins produits."""
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    stamp = report.created_at.replace(":", "").replace("-", "").split(".")[0]
    stem = f"{stamp}_{report.run_id[:8]}"
    json_path = directory / f"{stem}.json"
    md_path = directory / f"{stem}.md"
    json_path.write_text(
        json.dumps(report.to_dict(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    md_path.write_text(render_markdown(report), encoding="utf-8")
    return json_path, md_path
