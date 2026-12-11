#!/usr/bin/env python3
"""Évalue le retrieval sur un jeu de questions et écrit un rapport horodaté."""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from evaluation.runner import (
    DEFAULT_K,
    SearchFn,
    evaluate,
    load_dataset,
    save_report,
)


def _chunk_ids(retriever: Any, top_k: int) -> SearchFn:
    """Enveloppe un retriever en fonction retournant les identifiants de chunks."""

    def search(
        question: str,
        filters: Mapping[str, Any] | None = None,
    ) -> list[str]:
        return [
            result.chunk_id
            for result in retriever.search(question, top_k=top_k, filters=filters)
        ]

    return search


def _bm25_search(index_path: str, top_k: int) -> SearchFn:
    """Construit une fonction de recherche BM25 à partir d'un index."""
    from indexing.bm25_index import BM25Index
    from retrieval.bm25_retriever import BM25Retriever

    return _chunk_ids(BM25Retriever(BM25Index.load(index_path)), top_k)


def _dense_search(
    *,
    store: str,
    vectordb_path: str,
    embedding_model: str,
    collection_version: str,
    top_k: int,
) -> SearchFn:
    """Construit une fonction de recherche dense (embeddings + magasin vectoriel)."""
    from embedding.local_embedder import LocalEmbedder
    from indexing.chroma_store import ChromaStore
    from indexing.qdrant_store import QdrantStore
    from retrieval.dense_retriever import DenseRetriever

    cache_dir = os.getenv("FASTEMBED_CACHE_PATH", "data/cache/fastembed")
    embedder = LocalEmbedder(model_name=embedding_model, cache_dir=cache_dir)
    if store == "qdrant":
        vector_store = QdrantStore(
            embedder.dimension,
            path=Path(vectordb_path) / "qdrant",
            embedding_model=embedding_model,
            collection_version=collection_version,
        )
    else:
        vector_store = ChromaStore(
            Path(vectordb_path) / "chroma",
            embedding_model=embedding_model,
            collection_version=collection_version,
        )
    return _chunk_ids(DenseRetriever(embedder, vector_store), top_k)


def _hybrid_search(
    *,
    bm25_index: str,
    store: str,
    vectordb_path: str,
    embedding_model: str,
    collection_version: str,
    processed_dir: str,
    top_k: int,
    env: str | None,
) -> SearchFn:
    """Construit une fonction de recherche hybride (dense + BM25)."""
    from embedding.local_embedder import LocalEmbedder
    from indexing.bm25_index import BM25Index
    from indexing.chroma_store import ChromaStore
    from indexing.qdrant_store import QdrantStore
    from retrieval.bm25_retriever import BM25Retriever
    from retrieval.dense_retriever import DenseRetriever
    from retrieval.hybrid_retriever import HybridRetriever, load_retriever_config
    from retrieval.parent_resolver import ParentResolver

    cache_dir = os.getenv("FASTEMBED_CACHE_PATH", "data/cache/fastembed")
    embedder = LocalEmbedder(model_name=embedding_model, cache_dir=cache_dir)
    if store == "qdrant":
        vector_store = QdrantStore(
            embedder.dimension,
            path=Path(vectordb_path) / "qdrant",
            embedding_model=embedding_model,
            collection_version=collection_version,
        )
    else:
        vector_store = ChromaStore(
            Path(vectordb_path) / "chroma",
            embedding_model=embedding_model,
            collection_version=collection_version,
        )

    # L'évaluation compare des identifiants de chunks : désactiver l'expansion
    # vers les documents parents, qui renvoie des identifiants différents.
    config = replace(load_retriever_config(env), parent_document=False)
    parent_files = sorted(Path(processed_dir).glob("*.jsonl"))
    resolver = ParentResolver.from_jsonl(parent_files) if parent_files else None
    retriever = HybridRetriever(
        DenseRetriever(embedder, vector_store),
        BM25Retriever(BM25Index.load(bm25_index)),
        config,
        parent_resolver=resolver,
    )
    return _chunk_ids(retriever, top_k)


def _oracle_code_map(rows: list[dict[str, Any]]) -> dict[str, list[str]]:
    """Associe chaque question au(x) code(s) de son chunk gold (oracle)."""
    from api.catalog import code_filter_values

    mapping: dict[str, list[str]] = {}
    for row in rows:
        values: list[str] = []
        if row.get("code"):
            values.extend(code_filter_values([str(row["code"])]))
        relevant = row.get("relevant") or []
        if relevant:
            filename = str(relevant[0]).split(":", 1)[0]
            values.extend(code_filter_values([Path(filename).stem]))
        unique = list(dict.fromkeys(value for value in values if value))
        if unique:
            mapping[str(row.get("question", ""))] = unique
    return mapping


def _with_oracle_filters(
    search: SearchFn,
    rows: list[dict[str, Any]],
) -> SearchFn:
    """Enveloppe la recherche pour appliquer le filtre code déduit du gold."""
    codes_by_question = _oracle_code_map(rows)

    def filtered(question: str) -> list[str]:
        """Applique le filtre code oracle avant de lancer la recherche."""
        codes = codes_by_question.get(question)
        filters = {"code": codes} if codes else None
        return search(question, filters=filters)  # type: ignore[call-arg]

    return filtered


def main() -> int:
    """Exécute l'évaluation du retrieval depuis la ligne de commande."""
    parser = argparse.ArgumentParser(description="Évaluation du retrieval.")
    parser.add_argument("--dataset", default="evaluation/dataset.jsonl")
    parser.add_argument(
        "--retriever",
        choices=("precomputed", "bm25", "dense", "hybrid"),
        default="dense",
        help="Source des résultats : champ 'retrieved' ou exécution réelle.",
    )
    parser.add_argument("--bm25-index", default="data/processed/bm25.json")
    parser.add_argument("--store", choices=("chroma", "qdrant"), default="chroma")
    parser.add_argument("--vectordb-path", default="data/vectordb")
    parser.add_argument(
        "--embedding-model",
        default="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
    )
    parser.add_argument("--collection-version", default="v1")
    parser.add_argument("--processed-dir", default="data/processed")
    parser.add_argument("--env", default=None)
    parser.add_argument("--top-k", type=int, default=20)
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Nombre de questions évaluées (débogage rapide).",
    )
    parser.add_argument(
        "--code-filter",
        choices=("none", "oracle"),
        default="none",
        help="Filtre code : 'oracle' utilise le code du chunk gold (plafond).",
    )
    parser.add_argument(
        "--k", type=int, nargs="+", default=list(DEFAULT_K), help="Seuils Hit@k."
    )
    parser.add_argument("--report-dir", default="evaluation/reports")
    parser.add_argument(
        "--no-report", action="store_true", help="Ne pas écrire de rapport."
    )
    args = parser.parse_args()

    try:
        rows = load_dataset(args.dataset)
    except (FileNotFoundError, ValueError) as exc:
        print(exc)
        return 1

    if args.limit is not None:
        rows = rows[: args.limit]

    search: SearchFn | None
    if args.retriever == "precomputed":
        search = None
    elif args.retriever == "bm25":
        if not Path(args.bm25_index).exists():
            print(
                f"Index BM25 introuvable : {args.bm25_index}\n"
                "Construisez-le avec : make bm25"
            )
            return 1
        search = _bm25_search(args.bm25_index, args.top_k)
    elif args.retriever == "dense":
        try:
            search = _dense_search(
                store=args.store,
                vectordb_path=args.vectordb_path,
                embedding_model=args.embedding_model,
                collection_version=args.collection_version,
                top_k=args.top_k,
            )
        except Exception as exc:  # noqa: BLE001 - message CLI explicite
            print(f"Impossible d'initialiser le retriever dense : {exc}")
            return 1
    else:
        try:
            search = _hybrid_search(
                bm25_index=args.bm25_index,
                store=args.store,
                vectordb_path=args.vectordb_path,
                embedding_model=args.embedding_model,
                collection_version=args.collection_version,
                processed_dir=args.processed_dir,
                top_k=args.top_k,
                env=args.env,
            )
        except Exception as exc:  # noqa: BLE001 - message CLI explicite
            print(f"Impossible d'initialiser le retriever hybride : {exc}")
            return 1

    if search is not None and args.code_filter == "oracle":
        search = _with_oracle_filters(search, rows)
    if search is None and not any(row.get("retrieved") for row in rows):
        print(
            "Le jeu ne contient pas de champ 'retrieved' : "
            "utilisez --retriever bm25, dense ou hybrid."
        )
        return 1

    config_snapshot: dict[str, Any] = {
        "top_k": args.top_k,
        "embedding_model": args.embedding_model,
        "store": args.store if args.retriever in {"dense", "hybrid"} else None,
        "collection_version": args.collection_version,
        "code_filter": args.code_filter,
    }
    try:
        report = evaluate(
            rows,
            search=search,
            retriever=args.retriever,
            ks=args.k,
            dataset=args.dataset,
            config_snapshot=config_snapshot,
        )
    except (ImportError, RuntimeError) as exc:
        print(f"Évaluation impossible : {exc}")
        return 1

    print(f"Jeu : {report.dataset} ({report.size} questions)")
    for k in report.k:
        key = str(k)
        print(
            f"Hit@{k} : {report.hit_at_k[key]:.3f} | "
            f"NDCG@{k} : {report.ndcg_at_k[key]:.3f}"
        )
    print(f"MRR : {report.mrr:.3f}")
    print(
        f"Latence p50/p95 : {report.latency_p50_ms:.1f} / "
        f"{report.latency_p95_ms:.1f} ms"
    )
    if report.failures:
        print(f"Échecs de retrieval : {len(report.failures)}")

    if not args.no_report:
        json_path, md_path = save_report(report, args.report_dir)
        print(f"Rapport : {json_path} | {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
