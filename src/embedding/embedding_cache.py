"""Cache SQLite des embeddings pour éviter les recalculs."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path


class EmbeddingCache:
    """Cache SQLite persistant des vecteurs d'embedding par modèle et texte."""

    def __init__(self, path: str | Path = "data/cache/embeddings.sqlite") -> None:
        """Ouvre la base SQLite et crée la table si nécessaire."""
        self._path = Path(path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(self._path)
        self._connection.execute("PRAGMA journal_mode=WAL")
        self._connection.execute("PRAGMA synchronous=NORMAL")
        self._connection.execute(
            """
            CREATE TABLE IF NOT EXISTS embeddings (
                model TEXT NOT NULL,
                text_hash TEXT NOT NULL,
                vector TEXT NOT NULL,
                PRIMARY KEY (model, text_hash)
            )
            """
        )
        self._connection.commit()

    @staticmethod
    def _hash(text: str) -> str:
        """Calcule l'empreinte SHA-256 d'un texte."""
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    def get(self, model: str, text: str) -> list[float] | None:
        """Retourne le vecteur en cache, ou None s'il est absent."""
        row = self._connection.execute(
            "SELECT vector FROM embeddings WHERE model = ? AND text_hash = ?",
            (model, self._hash(text)),
        ).fetchone()
        return json.loads(row[0]) if row else None

    def put(self, model: str, text: str, vector: list[float]) -> None:
        """Enregistre ou remplace le vecteur associé à un modèle et un texte."""
        self.put_many(model, [(text, vector)])

    def put_many(self, model: str, items: list[tuple[str, list[float]]]) -> None:
        """Enregistre un lot de vecteurs en une seule transaction.

        Un commit par vecteur est très coûteux (fsync) et ralentit fortement
        l'indexation ; on regroupe donc les écritures.
        """
        if not items:
            return
        self._connection.executemany(
            "INSERT OR REPLACE INTO embeddings (model, text_hash, vector) VALUES (?, ?, ?)",
            [
                (model, self._hash(text), json.dumps(vector))
                for text, vector in items
            ],
        )
        self._connection.commit()

    def close(self) -> None:
        """Ferme la connexion SQLite."""
        self._connection.close()
