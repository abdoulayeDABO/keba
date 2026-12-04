"""Métadonnées attachées aux chunks."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class ChunkMetadata:
    source: str
    code: str
    title: str | None = None
    article: str | None = None
    pdf_page: int | None = None
    printed_page: int | None = None
    url: str | None = None
    status: str = "final"


def tag_metadata(**values: Any) -> ChunkMetadata:
    """Construit une métadonnée validée (les champs inconnus sont refusés)."""
    return ChunkMetadata(**values)


def as_dict(metadata: ChunkMetadata) -> dict[str, Any]:
    return asdict(metadata)
