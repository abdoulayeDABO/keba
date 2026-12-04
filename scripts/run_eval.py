#!/usr/bin/env python3
"""Lance l'évaluation du retrieval sur un jeu de questions JSONL."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from evaluation.retrieval_eval import hit_at_k, ndcg_at_k, reciprocal_rank


def _load_rows(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description="Évaluation du retrieval.")
    parser.add_argument("--dataset", default="evaluation/dataset.jsonl")
    args = parser.parse_args()

    dataset = Path(args.dataset)
    if not dataset.exists():
        print(f"Jeu d'évaluation introuvable : {dataset}")
        return 1

    rows = _load_rows(dataset)
    if not rows:
        print("Jeu d'évaluation vide.")
        return 1

    for k in (1, 3, 5, 10):
        hits = [hit_at_k(row.get("relevant", []), row.get("retrieved", []), k) for row in rows]
        ndcg = [ndcg_at_k(row.get("relevant", []), row.get("retrieved", []), k) for row in rows]
        print(f"Hit@{k} : {sum(hits) / len(hits):.3f} | NDCG@{k} : {sum(ndcg) / len(ndcg):.3f}")

    mrr = [reciprocal_rank(row.get("relevant", []), row.get("retrieved", [])) for row in rows]
    print(f"MRR : {sum(mrr) / len(mrr):.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
