"""Interface commune des modèles d'embedding."""

from __future__ import annotations

from abc import ABC, abstractmethod


class BaseEmbedder(ABC):
    """Interface abstraite commune à tous les modèles d'embedding."""

    @property
    def model_name(self) -> str:
        """Identifiant du modèle, utilisé comme clé de cache."""
        return type(self).__name__

    @property
    @abstractmethod
    def dimension(self) -> int:
        """Taille des vecteurs produits."""

    @abstractmethod
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Encode un lot de passages."""

    @abstractmethod
    def embed_query(self, text: str) -> list[float]:
        """Encode une requête."""
