from __future__ import annotations

from pathlib import Path

from embedding.base_embedder import BaseEmbedder
from embedding.cached_embedder import CachedEmbedder
from embedding.embedding_cache import EmbeddingCache
from embedding.local_embedder import LocalEmbedder
from embedding.openai_embedder import OpenAIEmbedder


class FakeEmbedder(BaseEmbedder):
    """Fournit un embedder déterministe pour les tests de cache."""

    def __init__(self) -> None:
        """Initialise le compteur d'appels de l'embedder factice."""
        self.calls = 0

    @property
    def model_name(self) -> str:
        """Retourne le nom de modèle factice."""
        return "fake-model"

    @property
    def dimension(self) -> int:
        """Retourne la dimension factice des vecteurs."""
        return 3

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Retourne un vecteur déterministe par texte et compte les appels."""
        self.calls += 1
        return [[float(len(text)), 1.0, 0.0] for text in texts]

    def embed_query(self, text: str) -> list[float]:
        """Retourne le vecteur du texte via l'embedding de documents."""
        return self.embed_documents([text])[0]


def test_cache_roundtrip(tmp_path: Path) -> None:
    """Vérifie l'écriture et la lecture des vecteurs dans le cache."""
    cache = EmbeddingCache(tmp_path / "cache.sqlite")
    cache.put("modele", "texte", [1.0, 2.0])

    assert cache.get("modele", "texte") == [1.0, 2.0]
    assert cache.get("autre", "texte") is None
    cache.close()


def test_cached_embedder_reuses_vectors(tmp_path: Path) -> None:
    """Vérifie que les vecteurs déjà calculés sont réutilisés sans rappel."""
    cache = EmbeddingCache(tmp_path / "cache.sqlite")
    fake = FakeEmbedder()
    embedder = CachedEmbedder(fake, cache)

    first = embedder.embed_documents(["a", "bb"])
    second = embedder.embed_documents(["a", "bb"])

    assert first == [[1.0, 1.0, 0.0], [2.0, 1.0, 0.0]]
    assert second == first
    assert fake.calls == 1
    cache.close()


def test_cached_embedder_only_computes_missing(tmp_path: Path) -> None:
    """Vérifie que seuls les textes absents du cache sont calculés."""
    cache = EmbeddingCache(tmp_path / "cache.sqlite")
    fake = FakeEmbedder()
    embedder = CachedEmbedder(fake, cache)

    embedder.embed_documents(["a"])
    embedder.embed_documents(["a", "bb"])

    assert fake.calls == 2
    assert embedder.embed_query("a") == [1.0, 1.0, 0.0]
    assert fake.calls == 2
    cache.close()


def test_l2_normalization() -> None:
    """Vérifie la normalisation L2, y compris pour un vecteur nul."""
    assert LocalEmbedder._normalize([3.0, 4.0]) == [0.6, 0.8]
    assert LocalEmbedder._normalize([0.0, 0.0]) == [0.0, 0.0]


def test_openai_dimensions() -> None:
    """Vérifie les dimensions des modèles d'embedding OpenAI."""
    assert OpenAIEmbedder(api_key="test").dimension == 3072
    assert (
        OpenAIEmbedder(model="text-embedding-3-small", api_key="test").dimension
        == 1536
    )
