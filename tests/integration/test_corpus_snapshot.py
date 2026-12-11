from __future__ import annotations

import json
from pathlib import Path

from chunking.chunker import ArticleChunk

SNAPSHOT_PATH = Path(__file__).parent.parent / "snapshots" / "chunks_summary.json"


def test_chunks_snapshot(corpus_chunks: dict[str, list[ArticleChunk]]) -> None:
    """Vérifie que le résumé des chunks produits correspond au snapshot enregistré."""
    expected = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))

    actual: dict[str, dict[str, object]] = {}
    for filename, chunks in corpus_chunks.items():
        types: dict[str, set[str]] = {}
        for chunk in chunks:
            types.setdefault(chunk.chunk_type, set()).add(chunk.parent_id)
        actual[filename] = {
            "articles": len(types.get("article", set())),
            "types": {kind: len(ids) for kind, ids in sorted(types.items())},
        }

    assert actual == expected
