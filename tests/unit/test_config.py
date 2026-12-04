from __future__ import annotations

import pytest

from generation.llm_client import load_llm_config
from retrieval.hybrid_retriever import load_retriever_config


def test_llm_config_local() -> None:
    config = load_llm_config(env="local")

    assert config.model == "llama3.1:8b"
    assert config.temperature == 0.0
    assert config.max_tokens == 1200


def test_retriever_config_local() -> None:
    config = load_retriever_config(env="local")

    assert config.dense_top_k == 5
    assert config.rrf_k == 60
    assert config.dense_weight == 0.6
    assert config.bm25_weight == 0.4


def test_unknown_profile_is_rejected() -> None:
    with pytest.raises(ValueError, match="Profil"):
        load_llm_config(env="inconnu")


def test_llm_config_prod_fallback() -> None:
    config = load_llm_config(env="prod")

    assert [provider.model for provider in config.fallback] == [
        "gpt-4o-mini",
        "llama3.1:8b",
    ]
