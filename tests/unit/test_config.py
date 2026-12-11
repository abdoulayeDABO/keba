from __future__ import annotations

import pytest

from generation.llm_client import load_llm_config
from retrieval.hybrid_retriever import load_retriever_config


def test_llm_config_test_profile() -> None:
    """Vérifie les valeurs de la configuration LLM pour le profil de recette."""
    config = load_llm_config(env="test")

    assert config.model == "llama3.2:1b"
    assert config.temperature == 0.0
    assert config.max_tokens == 800
    assert config.timeout_s == 240


def test_retriever_config_test_profile() -> None:
    """Vérifie les valeurs de la configuration du retriever pour la recette."""
    config = load_retriever_config(env="test")

    assert config.dense_top_k == 50
    assert config.rrf_k == 20
    assert config.dense_weight == 0.25
    assert config.bm25_weight == 0.75
    assert config.min_score == 0.0
    assert config.parent_document is False


def test_unknown_profile_is_rejected() -> None:
    """Vérifie qu'un profil inconnu est rejeté par une erreur de configuration."""
    with pytest.raises(ValueError, match="Profil"):
        load_llm_config(env="inconnu")


def test_llm_config_prod_fallback() -> None:
    """Vérifie l'ordre des modèles de repli de la configuration LLM en production."""
    config = load_llm_config(env="prod")

    assert [provider.model for provider in config.fallback] == ["gpt-4o-mini"]
