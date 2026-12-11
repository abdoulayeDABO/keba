#!/usr/bin/env python3
"""Génère un jeu d'évaluation élargi à partir des articles indexés."""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
import time
import unicodedata
from collections import defaultdict
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from dotenv import load_dotenv

from generation.llm_client import LLMClient, load_llm_config

DOC_META: dict[str, tuple[str, str]] = {
    "codedutravail.pdf": ("code-du-travail", "travail"),
    "codepenal.pdf": ("code-penal", "penal"),
    "CODE-DE-LA-FAMILLE.pdf": ("code-de-la-famille", "famille"),
    "COCC.pdf": ("cocc", "cocc"),
    "Code_electoral_partie_legislative.pdf": ("code-electoral", "electoral"),
    "avant-projet-acte-uniforme-ohada-droit-du-travail.pdf": ("ohada-travail", "ohada"),
}

PROMPT = """Tu construis un jeu d'évaluation pour un assistant juridique sénégalais.

À partir de l'extrait ci-dessous, écris UNE question autonome en français et sa réponse de référence.

Contraintes :
- La question doit être naturelle, concrète, et répondable uniquement avec l'extrait.
- Ne mentionne pas le numéro d'article, le nom du fichier ou le mot « article » dans la question.
- Ne recopie pas mot pour mot une phrase entière de l'extrait.
- La réponse de référence doit être concise (1 à 3 phrases), factuelle, sans citation [n].
- Si l'extrait est trop pauvre, ambigu ou principalement un tableau, réponds {{"skip": true}}.
- Sinon, réponds uniquement avec un JSON de la forme :
{{"question": "...", "reference_answer": "..."}}

Extrait :
{text}
"""


def _normalize(text: str) -> str:
    """Normalise une question pour détecter les doublons."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    without_accents = "".join(
        char for char in decomposed if not unicodedata.combining(char)
    )
    return re.sub(r"[^a-z0-9]+", " ", without_accents).strip()


def _strip_heading(text: str) -> str:
    """Retire l'en-tête d'article pour limiter la fuite du numéro dans la question."""
    stripped = re.sub(
        r"^\s*article\s+[^\s\.]+\s*[\-–—:\.]?\s*",
        "",
        text,
        count=1,
        flags=re.IGNORECASE,
    )
    return stripped.strip()


def _parse_json(raw: str) -> dict[str, Any] | None:
    """Extrait et parse le premier objet JSON d'une réponse LLM."""
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        parsed = json.loads(cleaned[start : end + 1])
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def _load_parents(
    processed_dir: Path,
) -> tuple[list[dict[str, Any]], set[str]]:
    """Charge les articles parents et l'ensemble des chunks référençables."""
    chunks: list[dict[str, Any]] = []
    for path in sorted(processed_dir.glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            if row.get("chunk_id") and row.get("parent_id"):
                chunks.append(row)

    all_chunk_ids = {str(chunk["chunk_id"]) for chunk in chunks}
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for chunk in chunks:
        grouped[str(chunk["parent_id"])].append(chunk)

    parents: list[dict[str, Any]] = []
    for parent_id, items in grouped.items():
        ordered = sorted(items, key=lambda item: int(item.get("chunk_index", 0)))
        best = max(ordered, key=lambda item: len(str(item.get("text", ""))))
        doc = str(best.get("chunk_id", "")).split(":", 1)[0]
        if doc not in DOC_META:
            continue
        article = str(best.get("article") or "").strip()
        text = "\n".join(str(item.get("text", "")) for item in ordered).strip()
        if not article or len(text) < 300 or len(text) > 6000:
            continue
        lowered = text.lower()
        if "sommaire" in lowered or "table des matières" in lowered:
            continue
        digit_ratio = sum(char.isdigit() for char in text) / max(len(text), 1)
        if digit_ratio > 0.18 or text.count("|") > 10:
            continue
        code, slug = DOC_META[doc]
        parents.append(
            {
                "parent_id": parent_id,
                "chunk_ids": [str(item["chunk_id"]) for item in ordered],
                "text": text[:3600],
                "article": article,
                "doc": doc,
                "code": code,
                "slug": slug,
            }
        )
    return parents, all_chunk_ids


def _article_leaked(question: str, article: str) -> bool:
    """Indique si la question contient le numéro d'article ou le mot « article »."""
    lowered = question.lower()
    if "article" in lowered:
        return True
    article_lower = article.lower()
    if article_lower and len(article_lower) > 2 and not article_lower.isdigit():
        return article_lower in lowered
    return False


def _valid_case(
    question: str,
    answer: str,
    article: str,
    used: set[str],
) -> tuple[bool, str]:
    """Valide une question/réponse générée et retourne la raison d'un rejet."""
    question = question.strip()
    answer = answer.strip()
    if not question or not answer:
        return False, "vide"
    if len(question) < 20 or len(question) > 300:
        return False, "longueur question"
    if len(answer) < 40 or len(answer) > 900:
        return False, "longueur réponse"
    if "[" in question or "]" in question:
        return False, "crochets"
    if _article_leaked(question, article):
        return False, "fuite article"
    if _normalize(question) in used:
        return False, "doublon"
    return True, ""


def _generate_case(
    parent: dict[str, Any],
    client: LLMClient,
) -> tuple[dict[str, str] | None, str]:
    """Génère une question et sa réponse de référence pour un article."""
    excerpt = _strip_heading(parent["text"])
    prompt = PROMPT.format(text=excerpt[:3000])

    for attempt in range(3):
        try:
            raw = client.complete([{"role": "user", "content": prompt}])
        except Exception as exc:  # noqa: BLE001 - on retente avec backoff
            message = str(exc)
            if attempt < 2:
                time.sleep(30 if "429" in message else 3)
                continue
            return None, message

        parsed = _parse_json(raw)
        if parsed is None:
            return None, "json invalide"
        if parsed.get("skip") is True:
            return None, "skip"

        question = parsed.get("question")
        answer = parsed.get("reference_answer")
        if not isinstance(question, str) or not isinstance(answer, str):
            return None, "champs manquants"
        return {"question": question, "reference_answer": answer}, ""

    return None, "échec API"


def main() -> int:
    """Génère le dataset élargi et l'écrit au format JSONL."""
    parser = argparse.ArgumentParser(
        description="Génère un jeu d'évaluation de 100 questions synthétiques."
    )
    parser.add_argument("--processed-dir", default="data/processed")
    parser.add_argument("--out", default="evaluation/dataset.jsonl")
    parser.add_argument("--target", type=int, default=100)
    parser.add_argument("--per-doc", type=int, default=17)
    parser.add_argument("--attempts-per-doc", type=int, default=30)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--sleep", type=float, default=1.0)
    parser.add_argument(
        "--checkpoint", default="evaluation/.dataset.partial.jsonl"
    )
    parser.add_argument("--env", default="prod")
    args = parser.parse_args()

    load_dotenv(_ROOT / ".env")
    if not os.getenv("GEMINI_API_KEY"):
        print("GEMINI_API_KEY absent : impossible de générer les questions.")
        return 1

    parents, all_chunk_ids = _load_parents(_ROOT / args.processed_dir)
    candidates = list(parents)
    rng = random.Random(args.seed)
    by_doc: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for parent in candidates:
        by_doc[parent["doc"]].append(parent)
    for items in by_doc.values():
        rng.shuffle(items)

    config = load_llm_config(args.env)
    client = LLMClient(config)
    target_new = args.target
    generated: list[dict[str, Any]] = []
    used_questions: set[str] = set()
    attempted: set[str] = set()
    checkpoint_path = _ROOT / args.checkpoint
    checkpoint_path.parent.mkdir(parents=True, exist_ok=True)

    if checkpoint_path.exists():
        for line in checkpoint_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            generated.append(row)
            used_questions.add(_normalize(str(row.get("question", ""))))
            parent_id = row.get("parent_id")
            if parent_id:
                attempted.add(str(parent_id))
        print(f"Reprise du checkpoint : {len(generated)} question(s).")

    def try_parent(parent: dict[str, Any]) -> bool:
        if parent["parent_id"] in attempted:
            return False
        attempted.add(parent["parent_id"])
        time.sleep(args.sleep)
        case, error = _generate_case(parent, client)
        if case is None:
            print(f"[skip] {parent['parent_id']}: {error}")
            return False
        ok, reason = _valid_case(
            case["question"], case["reference_answer"], parent["article"], used_questions
        )
        if not ok:
            print(f"[skip] {parent['parent_id']}: {reason}")
            return False
        question = case["question"].strip()
        used_questions.add(_normalize(question))
        generated.append(
            {
                "id": f"{parent['slug']}-syn-{len(generated) + 1:03d}",
                "code": parent["code"],
                "question": question,
                "relevant": parent["chunk_ids"],
                "reference_answer": case["reference_answer"].strip(),
                "source": "synthetic",
                "generator": config.model,
                "parent_id": parent["parent_id"],
            }
        )
        with checkpoint_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(generated[-1], ensure_ascii=False) + "\n")
        print(
            f"[ok] {generated[-1]['id']} ({parent['doc']}) "
            f"{len(generated)}/{target_new}"
        )
        return True

    for doc in sorted(by_doc):
        kept = 0
        for parent in by_doc[doc][: args.attempts_per_doc]:
            if kept >= args.per_doc or len(generated) >= target_new:
                break
            if try_parent(parent):
                kept += 1

    if len(generated) < target_new:
        for parent in candidates:
            if len(generated) >= target_new:
                break
            try_parent(parent)

    generated = generated[:target_new]
    merged = generated

    ids = [str(row["id"]) for row in merged]
    questions = [_normalize(str(row["question"])) for row in merged]
    if len(ids) != len(set(ids)):
        print("Identifiants dupliqués.")
        return 1
    if len(questions) != len(set(questions)):
        print("Questions dupliquées.")
        return 1
    for row in merged:
        missing = [item for item in row.get("relevant", []) if item not in all_chunk_ids]
        if not row.get("relevant") or missing:
            print(f"Références invalides pour {row['id']}: {missing}")
            return 1

    out_path = _ROOT / args.out
    out_path.write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in merged) + "\n",
        encoding="utf-8",
    )
    checkpoint_path.unlink(missing_ok=True)

    print(f"\nÉcrit {out_path} : {len(merged)} questions synthétiques.")
    if len(merged) < args.target:
        print(f"Objectif de {args.target} questions non atteint.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
