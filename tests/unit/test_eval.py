from __future__ import annotations

import json
from pathlib import Path

from evaluation.runner import (
    evaluate,
    load_dataset,
    percentile,
    render_markdown,
    save_report,
)


def test_percentile() -> None:
    """Vérifie le calcul des percentiles sur des listes triées et vides."""
    assert percentile([], 50) == 0.0
    assert percentile([42.0], 95) == 42.0
    assert percentile([1, 2, 3, 4, 5], 50) == 3.0
    assert percentile([1, 2, 3, 4, 5], 95) == 5.0


def test_load_dataset_has_minimum_rows() -> None:
    """Vérifie le jeu de 100 questions synthétiques et sa composition."""
    rows = load_dataset(Path("evaluation/dataset.jsonl"))

    assert len(rows) >= 100
    assert len({row["id"] for row in rows}) == len(rows)
    assert {row.get("source") for row in rows} == {"synthetic"}
    for row in rows:
        assert row["question"]
        assert row["relevant"]
        assert row["reference_answer"]


def test_evaluate_precomputed() -> None:
    """Vérifie l'évaluation sur des résultats déjà calculés."""
    rows = [
        {"id": "a", "question": "q1", "relevant": ["x"], "retrieved": ["x", "y"]},
        {"id": "b", "question": "q2", "relevant": ["z"], "retrieved": ["y", "z"]},
    ]

    report = evaluate(rows, retriever="precomputed", ks=[1, 2], dataset="test")

    assert report.size == 2
    assert report.hit_at_k["1"] == 0.5
    assert report.hit_at_k["2"] == 1.0
    assert report.mrr == 0.75
    assert report.latency_p50_ms == 0.0
    assert report.failures == []


def test_evaluate_runs_search_and_tracks_failures() -> None:
    """Vérifie l'évaluation via une recherche et le suivi des échecs."""
    rows = [{"id": "a", "question": "q1", "relevant": ["x"]}]
    calls: list[str] = []

    def search(question: str) -> list[str]:
        """Enregistre la question reçue et renvoie un résultat fixe."""
        calls.append(question)
        return ["y"]

    report = evaluate(rows, search=search, retriever="bm25", ks=[1])

    assert calls == ["q1"]
    assert report.hit_at_k["1"] == 0.0
    assert len(report.failures) == 1
    assert report.failures[0]["id"] == "a"


def test_save_report_writes_json_and_markdown(tmp_path: Path) -> None:
    """Vérifie l'écriture du rapport aux formats JSON et Markdown."""
    report = evaluate(
        [{"id": "a", "question": "q", "relevant": ["x"], "retrieved": ["x"]}],
        ks=[1],
        dataset="test",
    )

    json_path, md_path = save_report(report, tmp_path)

    assert json_path.exists()
    assert md_path.exists()
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert payload["hit_at_k"]["1"] == 1.0
    markdown = md_path.read_text(encoding="utf-8")
    assert "Hit@k" in markdown
    assert report.run_id[:8] in md_path.name


def test_render_markdown_reports_thresholds() -> None:
    """Vérifie que le rendu Markdown présente les seuils Hit@k."""
    report = evaluate(
        [{"id": "a", "question": "q", "relevant": ["x"], "retrieved": ["x"]}],
        ks=[5],
        dataset="test",
    )

    markdown = render_markdown(report)

    assert "Hit@5" in markdown
    assert "| 5 |" in markdown
