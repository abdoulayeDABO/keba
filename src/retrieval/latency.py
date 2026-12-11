"""Budget de latence par étape du pipeline."""

from __future__ import annotations

import time
from dataclasses import dataclass, field


@dataclass(slots=True)
class LatencyBudget:
    """Suit le temps écoulé et le budget restant pour une étape du pipeline."""

    budget_ms: float
    started_at: float = field(default_factory=time.monotonic)

    def elapsed_ms(self) -> float:
        """Retourne le temps écoulé en millisecondes depuis le démarrage."""
        return (time.monotonic() - self.started_at) * 1000.0

    def remaining_ms(self) -> float:
        """Retourne le budget restant en millisecondes, borné à zéro."""
        return max(0.0, self.budget_ms - self.elapsed_ms())

    def expired(self) -> bool:
        """Indique si le budget de latence est dépassé."""
        return self.elapsed_ms() >= self.budget_ms
