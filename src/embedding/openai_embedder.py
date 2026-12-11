"""Embeddings via l'API OpenAI (ou compatible)."""

from __future__ import annotations

import os

from embedding.base_embedder import BaseEmbedder


class OpenAIEmbedder(BaseEmbedder):
    """Embedder utilisant l'API OpenAI ou une API compatible."""

    def __init__(
        self,
        model: str = "text-embedding-3-large",
        *,
        api_key: str | None = None,
        base_url: str | None = None,
    ) -> None:
        """Configure le modèle, la clé API et l'URL de base."""
        self._model = model
        self._api_key = api_key or os.getenv("OPENAI_API_KEY")
        self._base_url = base_url or os.getenv("OPENAI_BASE_URL")
        if not self._api_key:
            raise ValueError("OPENAI_API_KEY est requis pour OpenAIEmbedder.")

    @property
    def model_name(self) -> str:
        """Retourne le nom du modèle configuré."""
        return self._model

    @property
    def dimension(self) -> int:
        """Retourne la dimension attendue selon le modèle."""
        return 3072 if "large" in self._model else 1536

    def _client(self) -> object:
        """Instancie un client OpenAI à la demande."""
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise RuntimeError("Le paquet 'openai' est requis : pip install openai") from exc
        return OpenAI(api_key=self._api_key, base_url=self._base_url)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Encode un lot de passages via l'API."""
        if not texts:
            return []
        client = self._client()
        response = client.embeddings.create(model=self._model, input=texts)  # type: ignore[attr-defined]
        return [list(item.embedding) for item in response.data]

    def embed_query(self, text: str) -> list[float]:
        """Encode une requête via l'API."""
        vectors = self.embed_documents([text])
        return vectors[0] if vectors else []
