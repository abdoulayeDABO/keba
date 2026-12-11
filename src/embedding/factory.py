"""Fabrique d'embedder pilotée par l'environnement.

Le fournisseur est choisi explicitement via `EMBEDDINGS_PROVIDER`
(`fastembed`/`local` pour l'auto-hébergé, `openai`/`cloud` pour une API
compatible OpenAI), et non plus deviné à partir du nom du modèle.
"""

from __future__ import annotations

import os

from embedding.base_embedder import BaseEmbedder

LOCAL_PROVIDERS = {"fastembed", "local", "self_hosted", "self-hosted"}
CLOUD_PROVIDERS = {"openai", "cloud", "api"}


def resolve_embedding_provider(model_name: str) -> str:
    """Résout le fournisseur d'embeddings depuis l'environnement ou le modèle."""
    provider = (os.getenv("EMBEDDINGS_PROVIDER") or "").strip().lower()
    if provider:
        return provider
    # Compatibilité : un nom de modèle OpenAI implique le fournisseur cloud.
    return "openai" if model_name.startswith("text-embedding-") else "fastembed"


def make_embedder(model_name: str) -> BaseEmbedder:
    """Instancie l'embedder correspondant au fournisseur résolu."""
    provider = resolve_embedding_provider(model_name)

    if provider in CLOUD_PROVIDERS:
        from embedding.openai_embedder import OpenAIEmbedder

        return OpenAIEmbedder(
            model=model_name,
            api_key=os.getenv("EMBEDDINGS_API_KEY") or os.getenv("OPENAI_API_KEY"),
            base_url=os.getenv("EMBEDDINGS_BASE_URL") or os.getenv("OPENAI_BASE_URL"),
        )

    if provider in LOCAL_PROVIDERS:
        from embedding.local_embedder import LocalEmbedder

        cache_dir = os.getenv("FASTEMBED_CACHE_PATH", "data/cache/fastembed")
        return LocalEmbedder(model_name=model_name, cache_dir=cache_dir)

    raise ValueError(
        f"Fournisseur d'embeddings inconnu : {provider}. "
        "Utilisez fastembed (auto-hébergé) ou openai (cloud)."
    )
