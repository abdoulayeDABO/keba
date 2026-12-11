"""Évaluation de la génération : citations, gold cité, refus et fidélité.

Les métriques sans LLM (précision des citations, gold cité, taux de refus) sont
calculées à partir des sources réellement récupérées. La fidélité est optionnelle
et nécessite un juge LLM distinct du générateur.
"""

from __future__ import annotations

import json
import re
import uuid
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from generation.citation_checker import CitationCheck, check_citations

_JUDGE_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)


@dataclass(frozen=True, slots=True)
class GeneratedAnswer:
    """Réponse produite pour une question, avec les chunks et textes récupérés."""

    answer: str
    source_chunk_ids: list[str] = field(default_factory=list)
    source_texts: list[str] = field(default_factory=list)
    refused: bool = False


@dataclass(frozen=True, slots=True)
class GenerationCase:
    """Détail d'une question évaluée."""

    id: str | None
    question: str
    refused: bool
    cited: list[int]
    valid_citations: list[int]
    invalid_citations: list[int]
    citation_coverage: float
    gold_cited: bool | None
    faithfulness: float | None = None


@dataclass(frozen=True, slots=True)
class GenerationReport:
    """Rapport agrégé de l'évaluation de génération."""

    run_id: str
    created_at: str
    dataset: str
    size: int
    citation_precision: float
    invalid_citation_rate: float
    citation_coverage: float
    gold_cited_rate: float | None
    refusal_rate: float
    faithfulness: float | None
    judged: int
    out_of_corpus_size: int
    out_of_corpus_refusal_rate: float | None
    cases: list[dict[str, Any]] = field(default_factory=list)
    config_snapshot: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Convertit le rapport en dictionnaire sérialisable."""
        return asdict(self)


AnswerFn = Callable[[str], GeneratedAnswer]
JudgeFn = Callable[[str, str, list[str]], float | None]


def citation_precision(check: CitationCheck) -> float:
    """Part des citations qui pointent vers une source réellement fournie."""
    if not check.cited:
        return 0.0
    return len(check.valid) / len(check.cited)


def gold_cited(
    cited_indices: Sequence[int],
    source_chunk_ids: Sequence[str],
    relevant: Sequence[str],
) -> bool | None:
    """Indique si un chunk attendu figure parmi les sources citées.

    Les citations `[n]` sont converties en identifiants de chunks via l'ordre des
    sources fournies au modèle. Retourne `None` si le jeu ne fournit pas de gold.
    """
    relevant_set = {str(item) for item in relevant if str(item)}
    if not relevant_set:
        return None

    cited_chunks = {
        source_chunk_ids[index - 1]
        for index in cited_indices
        if 1 <= index <= len(source_chunk_ids)
    }
    return bool(cited_chunks & relevant_set)


def parse_judge_score(raw: str) -> float | None:
    """Extrait un score de fidélité borné entre 0 et 1 depuis la réponse du juge."""
    match = _JUDGE_JSON_RE.search(raw)
    if match is None:
        return None
    try:
        payload = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None

    value = payload.get("faithfulness", payload.get("score"))
    try:
        score = float(value)
    except (TypeError, ValueError):
        return None
    return max(0.0, min(1.0, score))


def make_llm_judge(
    *,
    profile: str | None = None,
    model: str,
) -> JudgeFn:
    """Construit un juge LLM qui note la fidélité d'une réponse à ses extraits."""
    from generation.llm_client import LLMClient, load_llm_config

    client = LLMClient(load_llm_config(profile))

    def judge(question: str, answer: str, contexts: list[str]) -> float | None:
        prompt = (
            "Tu es un juge impartial. Évalue si chaque affirmation factuelle de la "
            "réponse est soutenue par les extraits fournis. Ne récompense pas le style. "
            "Réponds uniquement en JSON : "
            '{"faithfulness": <nombre entre 0 et 1>, "unsupported": ["..."]}.\n\n'
            f"Question :\n{question}\n\n"
            f"Réponse :\n{answer}\n\n"
            "Extraits :\n"
            + "\n\n".join(
                f"[{index}] {text}" for index, text in enumerate(contexts, start=1)
            )
        )
        raw = client.complete(
            [{"role": "user", "content": prompt}],
            model=model,
            temperature=0.0,
        )
        return parse_judge_score(raw)

    return judge


def _mean(values: Sequence[float]) -> float | None:
    """Retourne la moyenne ou `None` si la séquence est vide."""
    return sum(values) / len(values) if values else None


def _refusal_rate(
    rows: Sequence[dict[str, Any]],
    answer_fn: AnswerFn,
) -> tuple[int, float | None]:
    """Calcule le nombre de questions et le taux de refus sur un jeu donné."""
    if not rows:
        return 0, None
    refused = sum(1 for row in rows if answer_fn(str(row.get("question", ""))).refused)
    return len(rows), refused / len(rows)


def evaluate_generation(
    rows: Sequence[dict[str, Any]],
    answer_fn: AnswerFn,
    *,
    dataset: str = "evaluation/dataset.jsonl",
    judge: JudgeFn | None = None,
    judge_limit: int = 0,
    refusal_rows: Sequence[dict[str, Any]] | None = None,
    config_snapshot: dict[str, Any] | None = None,
) -> GenerationReport:
    """Évalue les réponses d'un corpus et, optionnellement, les refus hors corpus."""
    if not rows:
        raise ValueError("Jeu d'évaluation vide.")

    cases: list[GenerationCase] = []
    total_cited = 0
    total_valid = 0
    invalid_answers = 0
    coverages: list[float] = []
    gold: list[bool] = []
    refused_in_corpus = 0
    faithfulness_scores: list[float] = []
    judged = 0

    for row in rows:
        question = str(row.get("question", ""))
        generated = answer_fn(question)
        check = check_citations(generated.answer, len(generated.source_chunk_ids))

        total_cited += len(check.cited)
        total_valid += len(check.valid)
        if check.invalid:
            invalid_answers += 1
        coverages.append(check.coverage)
        if generated.refused:
            refused_in_corpus += 1

        gold_value = gold_cited(
            sorted(check.valid),
            generated.source_chunk_ids,
            row.get("relevant", []),
        )
        if gold_value is not None:
            gold.append(gold_value)

        faithfulness: float | None = None
        if (
            judge is not None
            and not generated.refused
            and (judge_limit <= 0 or judged < judge_limit)
        ):
            faithfulness = judge(question, generated.answer, generated.source_texts)
            if faithfulness is not None:
                faithfulness_scores.append(faithfulness)
                judged += 1

        cases.append(
            GenerationCase(
                id=row.get("id"),
                question=question,
                refused=generated.refused,
                cited=sorted(check.cited),
                valid_citations=sorted(check.valid),
                invalid_citations=sorted(check.invalid),
                citation_coverage=check.coverage,
                gold_cited=gold_value,
                faithfulness=faithfulness,
            )
        )

    out_of_corpus_size, out_of_corpus_refusal_rate = _refusal_rate(
        refusal_rows or [], answer_fn
    )

    return GenerationReport(
        run_id=str(uuid.uuid4()),
        created_at=datetime.now(UTC).isoformat(),
        dataset=dataset,
        size=len(rows),
        citation_precision=total_valid / total_cited if total_cited else 0.0,
        invalid_citation_rate=invalid_answers / len(rows),
        citation_coverage=sum(coverages) / len(coverages),
        gold_cited_rate=_mean([1.0 if item else 0.0 for item in gold]),
        refusal_rate=refused_in_corpus / len(rows),
        faithfulness=_mean(faithfulness_scores),
        judged=judged,
        out_of_corpus_size=out_of_corpus_size,
        out_of_corpus_refusal_rate=out_of_corpus_refusal_rate,
        cases=[asdict(case) for case in cases],
        config_snapshot={
            **(config_snapshot or {}),
            "judge_enabled": judge is not None,
            "judge_limit": judge_limit,
        },
    )


def render_markdown(report: GenerationReport) -> str:
    """Génère la représentation Markdown d'un rapport de génération."""
    lines = [
        f"# Rapport de génération — {report.created_at}",
        "",
        f"- Run : `{report.run_id}`",
        f"- Jeu : `{report.dataset}` ({report.size} questions)",
        "",
        "## Métriques",
        "",
        "| Métrique | Valeur |",
        "|---|---:|",
        f"| Précision des citations | {report.citation_precision:.3f} |",
        f"| Réponses avec citation invalide | {report.invalid_citation_rate:.3f} |",
        f"| Couverture des citations | {report.citation_coverage:.3f} |",
    ]
    if report.gold_cited_rate is not None:
        lines.append(f"| Gold cité | {report.gold_cited_rate:.3f} |")
    lines.append(f"| Refus sur le corpus | {report.refusal_rate:.3f} |")
    if report.faithfulness is not None:
        lines.append(
            f"| Fidélité (juge) | {report.faithfulness:.3f} "
            f"({report.judged} réponses) |"
        )
    lines.append("")

    if report.out_of_corpus_refusal_rate is not None:
        lines += [
            "## Hors corpus",
            "",
            f"- Questions : {report.out_of_corpus_size}",
            f"- Taux de refus : {report.out_of_corpus_refusal_rate:.3f}",
            "",
        ]

    failures = [
        case
        for case in report.cases
        if case.get("invalid_citations") or case.get("gold_cited") is False
    ]
    if failures:
        lines += ["## Réponses à examiner", ""]
        for case in failures:
            lines.append(
                f"- `{case.get('id')}` — {case.get('question')} "
                f"(gold cité : {case.get('gold_cited')}, citations invalides : "
                f"{case.get('invalid_citations')})"
            )
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def save_generation_report(
    report: GenerationReport,
    out_dir: str | Path,
) -> tuple[Path, Path]:
    """Écrit le rapport en JSON et Markdown et retourne les chemins produits."""
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    stamp = report.created_at.replace(":", "").replace("-", "").split(".")[0]
    stem = f"{stamp}_{report.run_id[:8]}_generation"
    json_path = directory / f"{stem}.json"
    md_path = directory / f"{stem}.md"
    json_path.write_text(
        json.dumps(report.to_dict(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    md_path.write_text(render_markdown(report), encoding="utf-8")
    return json_path, md_path
