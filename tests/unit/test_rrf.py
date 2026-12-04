from __future__ import annotations

from retrieval.hybrid_retriever import reciprocal_rank_fusion


def test_rrf_prefers_documents_present_in_both_rankings() -> None:
    fused = reciprocal_rank_fusion([["a", "b"], ["b", "c"]], k=60, weights=[0.6, 0.4])

    assert [chunk_id for chunk_id, _ in fused] == ["b", "a", "c"]


def test_rrf_rejects_invalid_weights() -> None:
    try:
        reciprocal_rank_fusion([["a"]], weights=[0.6, 0.4])
    except ValueError:
        return
    raise AssertionError("ValueError attendu")
