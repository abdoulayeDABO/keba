"""Manifeste d'index pour la reproductibilité."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-") or "default"


def corpus_hash(sha256_values: list[str]) -> str:
    digest = hashlib.sha256()
    for value in sorted(sha256_values):
        digest.update(value.encode("utf-8"))
    return digest.hexdigest()


@dataclass(frozen=True, slots=True)
class IndexManifest:
    index_id: str
    embedding_model: str
    embedding_dim: int
    chunker_version: str
    corpus_hash: str
    documents: int
    chunks: int
    created_at: str
    config_snapshot: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def create(
        cls,
        *,
        embedding_model: str,
        embedding_dim: int,
        chunker_version: str,
        corpus_hash: str,
        documents: int,
        chunks: int,
        version: str = "v1",
        config_snapshot: dict[str, Any] | None = None,
    ) -> IndexManifest:
        index_id = f"kebaa_{_slug(embedding_model)}_{version}"
        return cls(
            index_id=index_id,
            embedding_model=embedding_model,
            embedding_dim=embedding_dim,
            chunker_version=chunker_version,
            corpus_hash=corpus_hash,
            documents=documents,
            chunks=chunks,
            created_at=datetime.now(timezone.utc).isoformat(),
            config_snapshot=dict(config_snapshot or {}),
        )

    def save(self, path: str | Path) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(asdict(self), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    @classmethod
    def load(cls, path: str | Path) -> IndexManifest:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(**raw)
