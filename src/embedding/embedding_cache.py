"""Cache SQLite des embeddings pour éviter les recalculs."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path


class EmbeddingCache:
    def __init__(self, path: str | Path = "data/cache/embeddings.sqlite") -> None:
        self._path = Path(path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(self._path)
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
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    def get(self, model: str, text: str) -> list[float] | None:
        row = self._connection.execute(
            "SELECT vector FROM embeddings WHERE model = ? AND text_hash = ?",
            (model, self._hash(text)),
        ).fetchone()
        return json.loads(row[0]) if row else None

    def put(self, model: str, text: str, vector: list[float]) -> None:
        self._connection.execute(
            "INSERT OR REPLACE INTO embeddings (model, text_hash, vector) VALUES (?, ?, ?)",
            (model, self._hash(text), json.dumps(vector)),
        )
        self._connection.commit()

    def close(self) -> None:
        self._connection.close()
