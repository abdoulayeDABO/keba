"""Vérification des citations d'une réponse contre les sources fournies."""

from __future__ import annotations

import re
from dataclasses import dataclass

CITATION_RE = re.compile(r"\[(\d+)\]")


@dataclass(frozen=True, slots=True)
class CitationCheck:
    cited: frozenset[int]
    valid: frozenset[int]
    invalid: frozenset[int]
    coverage: float

    @property
    def is_valid(self) -> bool:
        return bool(self.valid) and not self.invalid


def extract_citations(answer: str) -> list[int]:
    return [int(match) for match in CITATION_RE.findall(answer)]


def check_citations(answer: str, source_count: int) -> CitationCheck:
    cited = frozenset(extract_citations(answer))
    valid = frozenset(index for index in cited if 1 <= index <= source_count)
    invalid = cited - valid
    coverage = len(valid) / source_count if source_count > 0 else 0.0
    return CitationCheck(
        cited=cited,
        valid=valid,
        invalid=invalid,
        coverage=coverage,
    )
