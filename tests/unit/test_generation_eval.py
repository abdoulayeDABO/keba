from __future__ import annotations

import json
from pathlib import Path

from evaluation.generation_eval import (
    GeneratedAnswer,
    citation_precision,
    evaluate_generation,
    gold_cited,
    parse_judge_score,
    render_markdown,
    save_generation_report,
)
from generation.citation_checker import check_citations


def test_citation_precision() -> None:
    """Vérifie la part de citations valides parmi les citations émises."""
    assert citation_precision(check_citations("Aucune citation [1].", 1)) == 1.0
    assert citation_precision(check_citations("Deux citations [1] [3].", 2)) == 0.5
    assert citation_precision(check_citations("Pas de citation.", 2)) == 0.0


def test_gold_cited_maps_citation_indices_to_chunks() -> None:
    """Vérifie que [n] est relié au bon identifiant de chunk."""
    sources = ["chunk-a", "chunk-b", "chunk-c"]

    assert gold_cited([1], sources, ["chunk-a"]) is True
    assert gold_cited([2], sources, ["chunk-a"]) is False
    assert gold_cited([4], sources, ["chunk-a"]) is False
    assert gold_cited([1], sources, []) is None


def test_parse_judge_score_is_bounded() -> None:
    """Vérifie l'extraction et le bornage du score renvoyé par le juge."""
    assert parse_judge_score('{"faithfulness": 0.75}') == 0.75
    assert parse_judge_score('{"score": 2}') == 1.0
    assert parse_judge_score("pas de json") is None


def test_evaluate_generation_aggregates_metrics() -> None:
    """Vérifie l'agrégation des citations, du gold cité et des refus."""
    by_question = {
        "bonne réponse": GeneratedAnswer(
            answer="Réponse [1].",
            source_chunk_ids=["chunk-a", "chunk-b"],
            source_texts=["texte a", "texte b"],
        ),
        "réponse invalide": GeneratedAnswer(
            answer="Réponse [3].",
            source_chunk_ids=["chunk-x", "chunk-y"],
            source_texts=["texte x", "texte y"],
            refused=True,
        ),
    }
    rows = [
        {"id": "1", "question": "bonne réponse", "relevant": ["chunk-a"]},
        {"id": "2", "question": "réponse invalide", "relevant": ["chunk-z"]},
    ]

    def answer_fn(question: str) -> GeneratedAnswer:
        """Retourne la réponse préparée pour la question."""
        return by_question[question]

    report = evaluate_generation(rows, answer_fn, dataset="test")

    assert report.size == 2
    assert report.citation_precision == 0.5
    assert report.invalid_citation_rate == 0.5
    assert report.citation_coverage == 0.25
    assert report.gold_cited_rate == 0.5
    assert report.refusal_rate == 0.5
    assert report.faithfulness is None


def test_evaluate_generation_runs_judge_on_valid_answers() -> None:
    """Vérifie que le juge ne note que les réponses non refusées."""
    rows = [
        {"id": "1", "question": "q1", "relevant": ["chunk-a"]},
        {"id": "2", "question": "q2", "relevant": ["chunk-b"]},
    ]
    judged: list[str] = []

    def answer_fn(question: str) -> GeneratedAnswer:
        """Retourne une réponse valide pour q1 et un refus pour q2."""
        if question == "q1":
            return GeneratedAnswer(
                answer="Réponse [1].",
                source_chunk_ids=["chunk-a"],
            )
        return GeneratedAnswer(answer="Refus.", refused=True)

    def judge(question: str, answer: str, contexts: list[str]) -> float:
        """Enregistre les questions notées et retourne un score fixe."""
        judged.append(question)
        return 0.8

    report = evaluate_generation(rows, answer_fn, dataset="test", judge=judge)

    assert judged == ["q1"]
    assert report.judged == 1
    assert report.faithfulness == 0.8


def test_evaluate_generation_measures_out_of_corpus_refusals() -> None:
    """Vérifie le taux de refus sur des questions hors corpus."""
    rows = [{"id": "1", "question": "q1", "relevant": ["chunk-a"]}]
    refusal_rows = [
        {"id": "h1", "question": "hors 1"},
        {"id": "h2", "question": "hors 2"},
    ]

    def answer_fn(question: str) -> GeneratedAnswer:
        """Répond dans le corpus et refuse une question hors corpus sur deux."""
        if question == "hors 1":
            return GeneratedAnswer(answer="Refus.", refused=True)
        return GeneratedAnswer(
            answer="Réponse [1].",
            source_chunk_ids=["chunk-a"],
        )

    report = evaluate_generation(
        rows,
        answer_fn,
        dataset="test",
        refusal_rows=refusal_rows,
    )

    assert report.out_of_corpus_size == 2
    assert report.out_of_corpus_refusal_rate == 0.5


def test_save_generation_report_writes_files(tmp_path: Path) -> None:
    """Vérifie l'écriture JSON et Markdown du rapport de génération."""
    report = evaluate_generation(
        [{"id": "1", "question": "q", "relevant": ["chunk-a"]}],
        lambda question: GeneratedAnswer(
            answer="Réponse [1].",
            source_chunk_ids=["chunk-a"],
        ),
        dataset="test",
    )

    json_path, md_path = save_generation_report(report, tmp_path)

    assert json_path.exists()
    assert md_path.exists()
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert payload["citation_precision"] == 1.0
    assert "Précision des citations" in render_markdown(report)
