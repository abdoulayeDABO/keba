"""Construction du prompt de génération avec sources citées."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from jinja2 import Template

DEFAULT_TEMPLATE_PATH = (
    Path(__file__).resolve().parents[2] / "prompts" / "answer.jinja"
)
MAX_QUESTION_CHARS = 2000
MAX_SOURCE_CHARS = 6000


@dataclass(frozen=True, slots=True)
class Source:
    """Source documentaire utilisée pour construire le prompt."""

    citation: str
    text: str
    url: str | None = None
    code: str | None = None
    article: str | None = None
    page: int | None = None
    statut: str | None = None


@lru_cache(maxsize=4)
def _load_template(path: str) -> Template:
    """Charge et met en cache le template Jinja depuis le chemin donné."""
    return Template(Path(path).read_text(encoding="utf-8"))


def build_prompt(
    question: str,
    sources: list[Source],
    *,
    history: list[dict[str, str]] | None = None,
    technical: bool = False,
    template_path: str | Path | None = None,
) -> str:
    """Construit le prompt final à partir de la question, des sources et de l'historique."""
    question = question.strip()
    if not question:
        raise ValueError("La question ne peut pas être vide.")
    if len(question) > MAX_QUESTION_CHARS:
        raise ValueError(
            f"La question dépasse la taille maximale de {MAX_QUESTION_CHARS} caractères."
        )
    if not sources:
        raise ValueError("Au moins une source est requise.")

    bounded_sources = [
        Source(
            citation=source.citation,
            text=source.text[:MAX_SOURCE_CHARS],
            url=source.url,
            code=source.code,
            article=source.article,
            page=source.page,
            statut=source.statut,
        )
        for source in sources
    ]
    template = _load_template(str(template_path or DEFAULT_TEMPLATE_PATH))
    return template.render(
        question=question,
        sources=bounded_sources,
        history=history or [],
        technical=technical,
    )
