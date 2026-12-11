#!/usr/bin/env python3
"""Évalue la génération : citations, gold cité, refus et fidélité optionnelle."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

load_dotenv(_ROOT / ".env")

from evaluation.generation_eval import (
    GeneratedAnswer,
    evaluate_generation,
    make_llm_judge,
    save_generation_report,
)
from evaluation.runner import load_dataset
from generation.citation_checker import check_citations
from rag.pipeline import REFUSAL_MESSAGE


def _answer_fn(pipeline: Any) -> Any:
    """Construit la fonction de génération utilisée par l'évaluation."""

    def answer(question: str) -> GeneratedAnswer:
        """Prépare la requête, génère la réponse et conserve les chunks récupérés."""
        prepared = pipeline.prepare(question)
        if prepared.refused or prepared.prompt is None:
            return GeneratedAnswer(answer=REFUSAL_MESSAGE, refused=True)

        raw = "".join(pipeline.stream_prepared(prepared))
        check = check_citations(raw, len(prepared.sources))
        return GeneratedAnswer(
            answer=raw,
            source_chunk_ids=[result.chunk_id for result in prepared.results],
            source_texts=[source.text for source in prepared.sources],
            refused=not check.is_valid,
        )

    return answer


def main() -> int:
    """Exécute l'évaluation de génération depuis la ligne de commande."""
    parser = argparse.ArgumentParser(description="Évaluation de la génération.")
    parser.add_argument("--dataset", default="evaluation/dataset.jsonl")
    parser.add_argument(
        "--refusal-dataset",
        default="evaluation/refusal_questions.jsonl",
        help="Questions hors corpus pour mesurer les refus corrects.",
    )
    parser.add_argument(
        "--no-refusal",
        action="store_true",
        help="Ne pas évaluer les questions hors corpus.",
    )
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--env", default=None)
    parser.add_argument(
        "--mode",
        choices=("auto", "bm25", "dense", "hybrid"),
        default=None,
    )
    parser.add_argument("--max-sources", type=int, default=8)
    parser.add_argument("--report-dir", default="evaluation/reports")
    parser.add_argument("--no-report", action="store_true")
    parser.add_argument(
        "--judge",
        action="store_true",
        help="Active la fidélité par juge LLM (distinct du générateur).",
    )
    parser.add_argument(
        "--judge-model",
        default=None,
        help="Modèle juge, par exemple un modèle plus fort que le générateur.",
    )
    parser.add_argument(
        "--judge-profile",
        default=None,
        help="Profil de config/llm_config.yaml pour le juge (base_url et clé).",
    )
    parser.add_argument(
        "--judge-limit",
        type=int,
        default=30,
        help="Nombre maximum de réponses notées par le juge (0 = illimité).",
    )
    args = parser.parse_args()

    judge_model = args.judge_model or os.getenv("JUDGE_MODEL")
    if args.judge and not judge_model:
        parser.error(
            "--judge-model ou la variable JUDGE_MODEL est requise avec --judge."
        )

    try:
        rows = load_dataset(args.dataset)
    except (FileNotFoundError, ValueError) as exc:
        print(exc)
        return 1

    if args.limit > 0:
        rows = rows[: args.limit]

    refusal_rows = None
    refusal_path = Path(args.refusal_dataset)
    if not args.no_refusal and refusal_path.exists():
        refusal_rows = load_dataset(refusal_path)

    try:
        from rag.factory import build_pipeline

        pipeline = build_pipeline(
            env=args.env,
            mode=args.mode,
            max_sources=args.max_sources,
        )
    except Exception as exc:  # noqa: BLE001 - message CLI explicite
        print(f"Impossible de construire le pipeline : {exc}")
        return 1

    judge = (
        make_llm_judge(profile=args.judge_profile or args.env, model=str(judge_model))
        if args.judge
        else None
    )

    try:
        report = evaluate_generation(
            rows,
            _answer_fn(pipeline),
            dataset=args.dataset,
            judge=judge,
            judge_limit=args.judge_limit,
            refusal_rows=refusal_rows,
            config_snapshot={
                "retrieval_mode": getattr(pipeline, "retrieval_mode", args.mode),
                "max_sources": args.max_sources,
                "env": args.env or os.getenv("APP_ENV"),
                "judge_model": judge_model if args.judge else None,
            },
        )
    except Exception as exc:  # noqa: BLE001 - message CLI explicite
        print(f"Évaluation impossible : {exc}")
        return 1

    print(f"Jeu : {report.dataset} ({report.size} questions)")
    print(f"Précision des citations : {report.citation_precision:.3f}")
    print(f"Réponses avec citation invalide : {report.invalid_citation_rate:.3f}")
    print(f"Couverture des citations : {report.citation_coverage:.3f}")
    if report.gold_cited_rate is not None:
        print(f"Gold cité : {report.gold_cited_rate:.3f}")
    print(f"Refus sur le corpus : {report.refusal_rate:.3f}")
    if report.faithfulness is not None:
        print(f"Fidélité (juge, {report.judged} réponses) : {report.faithfulness:.3f}")
    if report.out_of_corpus_refusal_rate is not None:
        print(
            "Hors corpus : "
            f"{report.out_of_corpus_refusal_rate:.3f} de refus "
            f"({report.out_of_corpus_size} questions)"
        )

    if not args.no_report:
        json_path, md_path = save_generation_report(report, args.report_dir)
        print(f"Rapport : {json_path} | {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
