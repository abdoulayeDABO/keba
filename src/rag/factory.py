"""Construction du pipeline RAG (BM25, dense ou hybride) + LangChain."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from pydantic import SecretStr

from embedding.factory import make_embedder
from generation.llm_client import LLMClient, LLMConfig, load_llm_config
from indexing.bm25_index import BM25Index
from indexing.manifest import IndexManifest
from rag.pipeline import RAGPipeline
from retrieval.bm25_retriever import BM25Retriever
from retrieval.dense_retriever import DenseRetriever
from retrieval.hybrid_retriever import HybridRetriever, load_retriever_config
from retrieval.parent_resolver import ParentResolver
from retrieval.query_variants import QueryVariantGenerator

DEFAULT_BM25_PATH = "data/processed/bm25.json"
DEFAULT_MANIFEST_PATH = "data/processed/index_manifest.json"
DEFAULT_CHROMA_PATH = "data/vectordb/chroma"
DEFAULT_PROCESSED_DIR = "data/processed"
DEFAULT_EMBEDDING_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
DEFAULT_COLLECTION_VERSION = "v1"


def _chat_model(config: LLMConfig) -> Any:
    """Instancie le modèle de chat LangChain à partir de la configuration LLM."""
    from langchain_openai import ChatOpenAI

    api_key = os.getenv(config.api_key_env) or "not-needed"
    return ChatOpenAI(
        model=config.model,
        base_url=config.base_url,
        api_key=SecretStr(api_key),
        temperature=config.temperature,
        max_completion_tokens=config.max_tokens,
        timeout=config.timeout_s,
    )


def _load_manifest(path: str | Path) -> IndexManifest | None:
    """Charge le manifeste d'index s'il existe."""
    manifest_path = Path(path)
    if not manifest_path.exists():
        return None
    return IndexManifest.load(manifest_path)


def _collection_version(manifest: IndexManifest | None) -> str:
    """Déduit la version de collection depuis l'identifiant du manifeste."""
    if manifest is None:
        return DEFAULT_COLLECTION_VERSION
    return manifest.index_id.rsplit("_", 1)[-1] or DEFAULT_COLLECTION_VERSION


def _build_bm25_retriever(bm25_path: str | Path) -> BM25Retriever:
    """Charge l'index BM25 local."""
    path = Path(bm25_path)
    if not path.exists():
        raise FileNotFoundError(f"Index BM25 introuvable : {path}. Lancez : make bm25")
    return BM25Retriever(BM25Index.load(path))


def _dense_components(
    manifest_path: str | Path,
    chroma_path: str | Path,
) -> tuple[Any, Any]:
    """Charge l'embedder et le magasin Chroma selon le manifeste d'index."""
    from indexing.chroma_store import ChromaStore

    manifest = _load_manifest(manifest_path)
    model_name = (
        manifest.embedding_model
        if manifest is not None
        else os.getenv("EMBEDDINGS_MODEL", DEFAULT_EMBEDDING_MODEL)
    )
    embedder = make_embedder(model_name)
    store = ChromaStore(
        Path(chroma_path),
        embedding_model=embedder.model_name,
        collection_version=_collection_version(manifest),
    )
    return embedder, store


def _build_hybrid_retriever(
    *,
    bm25_path: str | Path,
    manifest_path: str | Path,
    chroma_path: str | Path,
    processed_dir: str | Path,
    env: str | None,
) -> HybridRetriever:
    """Construit le retriever hybride dense + BM25 à partir de Chroma."""
    embedder, store = _dense_components(manifest_path, chroma_path)
    parent_files = sorted(Path(processed_dir).glob("*.jsonl"))
    resolver = ParentResolver.from_jsonl(parent_files) if parent_files else None

    return HybridRetriever(
        DenseRetriever(embedder, store),
        _build_bm25_retriever(bm25_path),
        load_retriever_config(env),
        parent_resolver=resolver,
    )


def _resolve_mode(
    mode: str | None,
    *,
    manifest_path: str | Path,
    chroma_path: str | Path,
) -> str:
    """Résout le mode de retrieval : auto, bm25, dense ou hybride."""
    selected = (mode or os.getenv("RETRIEVAL_MODE") or "auto").strip().lower()
    if selected == "auto":
        # V1 : recherche dense seule (pas d'hybride) dès que l'index vectoriel
        # existe, sinon repli sur BM25 pour rester léger.
        has_vectors = Path(manifest_path).exists() and Path(chroma_path).exists()
        return "dense" if has_vectors else "bm25"
    if selected not in {"bm25", "dense", "hybrid"}:
        raise ValueError(
            f"Mode de retrieval inconnu : {selected}. "
            "Utilisez auto, bm25, dense ou hybrid."
        )
    return selected


def build_pipeline(
    *,
    bm25_path: str | Path = DEFAULT_BM25_PATH,
    manifest_path: str | Path = DEFAULT_MANIFEST_PATH,
    chroma_path: str | Path = DEFAULT_CHROMA_PATH,
    processed_dir: str | Path = DEFAULT_PROCESSED_DIR,
    max_sources: int = 8,
    env: str | None = None,
    mode: str | None = None,
) -> RAGPipeline:
    """Construit un pipeline RAG avec le retrieval et la génération LangChain."""
    selected = _resolve_mode(
        mode,
        manifest_path=manifest_path,
        chroma_path=chroma_path,
    )
    has_vectors = Path(manifest_path).exists() and Path(chroma_path).exists()
    if selected == "hybrid" and not has_vectors:
        raise FileNotFoundError("Index vectoriel introuvable. Lancez : make vectors")
    if selected == "dense" and not has_vectors:
        # V1 légère : sans index vectoriel, on retombe sur BM25 au lieu d'échouer.
        selected = "bm25"

    retriever: Any
    if selected == "hybrid":
        retriever = _build_hybrid_retriever(
            bm25_path=bm25_path,
            manifest_path=manifest_path,
            chroma_path=chroma_path,
            processed_dir=processed_dir,
            env=env,
        )
    elif selected == "dense":
        embedder, store = _dense_components(manifest_path, chroma_path)
        retriever = DenseRetriever(embedder, store)
    else:
        retriever = _build_bm25_retriever(bm25_path)

    config = load_llm_config(env)
    variant_generator = None
    if os.getenv("QUERY_TRANSLATION", "off").strip().lower() in {
        "1",
        "on",
        "true",
        "yes",
    }:
        variant_generator = QueryVariantGenerator(
            LLMClient(config),
            model=config.small_model,
        )
    pipeline = RAGPipeline(
        retriever,  # type: ignore[arg-type]
        chat_model=_chat_model(config),
        variant_generator=variant_generator,
        max_sources=max_sources,
    )
    pipeline.retrieval_mode = selected
    return pipeline
