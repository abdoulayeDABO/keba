"""Génération de variantes de requête pour le RAG Fusion."""

from __future__ import annotations

import re
from pathlib import Path

from jinja2 import Template

from generation.llm_client import LLMClient
from retrieval.latency import LatencyBudget

DEFAULT_PROMPT_PATH = (
    Path(__file__).resolve().parents[2] / "prompts" / "query_variants.jinja"
)


class QueryVariantGenerator:
    """Génère des variantes d'une requête via un LLM pour le RAG Fusion."""

    def __init__(
        self,
        client: LLMClient,
        *,
        max_variants: int = 4,
        model: str | None = None,
        prompt_path: str | Path | None = None,
    ) -> None:
        """Initialise le générateur et charge le gabarit de prompt."""
        if max_variants < 1:
            raise ValueError("max_variants doit être supérieur ou égal à 1.")
        self._client = client
        self._max_variants = max_variants
        self._model = model
        path = Path(prompt_path) if prompt_path is not None else DEFAULT_PROMPT_PATH
        self._template = Template(path.read_text(encoding="utf-8"))

    def generate(self, query: str, *, budget_ms: float | None = None) -> list[str]:
        """Génère jusqu'à `max_variants` reformulations, en incluant la question."""
        question = query.strip()
        if not question:
            return []

        budget = LatencyBudget(budget_ms) if budget_ms is not None else None
        if budget is not None and budget.expired():
            return [question]

        prompt = self._template.render(
            question=question,
            max_variants=max(0, self._max_variants - 1),
        )
        try:
            raw = self._client.complete(
                [{"role": "user", "content": prompt}],
                model=self._model,
                temperature=0.2,
            )
        except Exception:  # noqa: BLE001
            return [question]

        if budget is not None and budget.expired():
            return [question]

        candidates = [question]
        known = {question.lower()}
        for line in raw.splitlines():
            cleaned = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", line).strip().strip('"')
            if not cleaned or cleaned.lower() in known:
                continue
            candidates.append(cleaned)
            known.add(cleaned.lower())
            if len(candidates) >= self._max_variants:
                break
        return candidates
