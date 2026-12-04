from __future__ import annotations

from evaluation.retrieval_eval import hit_at_k, ndcg_at_k, reciprocal_rank


def test_hit_at_k() -> None:
    assert hit_at_k({"b"}, ["a", "b"], 2) == 1.0
    assert hit_at_k({"c"}, ["a", "b"], 2) == 0.0


def test_reciprocal_rank() -> None:
    assert reciprocal_rank({"b"}, ["a", "b"]) == 0.5
    assert reciprocal_rank({"c"}, ["a", "b"]) == 0.0


def test_ndcg_at_k() -> None:
    assert ndcg_at_k({"a"}, ["a", "b"], 5) == 1.0
    assert ndcg_at_k(set(), ["a", "b"], 5) == 0.0
