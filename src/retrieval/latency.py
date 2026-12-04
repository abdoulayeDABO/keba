"""Budget de latence par étape du pipeline."""

from __future__ import annotations

import time
from dataclasses import dataclass, field


@dataclass(slots=True)
class LatencyBudget:
    budget_ms: float
    started_at: float = field(default_factory=time.monotonic)

    def elapsed_ms(self) -> float:
        return (time.monotonic() - self.started_at) * 1000.0

    def remaining_ms(self) -> float:
        return max(0.0, self.budget_ms - self.elapsed_ms())

    def expired(self) -> bool:
        return self.elapsed_ms() >= self.budget_ms
