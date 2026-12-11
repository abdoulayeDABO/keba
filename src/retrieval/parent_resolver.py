"""Reconstruction et résolution de l'article parent complet."""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from retrieval.retriever import SearchResult


@dataclass(frozen=True, slots=True)
class ParentDocument:
    """Document parent reconstitué à partir de ses chunks."""

    parent_id: str
    text: str
    payload: dict[str, Any] = field(default_factory=dict)


class ParentResolver:
    """Remplace les chunks retrouvés par leur article parent complet."""

    def __init__(self, parents: Mapping[str, ParentDocument]) -> None:
        """Initialise le résolveur avec les documents parents indexés par identifiant."""
        self._parents = dict(parents)

    @classmethod
    def from_chunks(cls, chunks: Iterable[Mapping[str, Any]]) -> ParentResolver:
        """Reconstruit les parents en regroupant les chunks par `parent_id`."""
        grouped: dict[str, list[Mapping[str, Any]]] = {}
        for chunk in chunks:
            parent_id = chunk.get("parent_id")
            if not parent_id:
                continue
            grouped.setdefault(str(parent_id), []).append(chunk)

        parents: dict[str, ParentDocument] = {}
        for parent_id, items in grouped.items():
            ordered = sorted(items, key=lambda item: int(item.get("chunk_index", 0)))
            text = "\n".join(str(item.get("text", "")) for item in ordered)
            payload = dict(ordered[0])
            payload["text"] = text
            payload["parent_id"] = parent_id
            parents[parent_id] = ParentDocument(
                parent_id=parent_id,
                text=text,
                payload=payload,
            )
        return cls(parents)

    @classmethod
    def from_jsonl(cls, paths: Iterable[str | Path]) -> ParentResolver:
        """Construit le résolveur à partir de fichiers JSONL de chunks."""
        chunks: list[Mapping[str, Any]] = []
        for raw_path in paths:
            for line in Path(raw_path).read_text(encoding="utf-8").splitlines():
                if line.strip():
                    chunks.append(json.loads(line))
        return cls.from_chunks(chunks)

    def resolve(self, results: list[SearchResult]) -> list[SearchResult]:
        """Remplace chaque résultat par son parent quand il est connu."""
        resolved: list[SearchResult] = []
        for result in results:
            parent_id = result.payload.get("parent_id")
            parent = self._parents.get(str(parent_id)) if parent_id else None
            if parent is None:
                resolved.append(result)
                continue
            resolved.append(
                SearchResult(
                    chunk_id=parent.parent_id,
                    score=result.score,
                    payload=dict(parent.payload),
                )
            )
        return resolved
