"""Construction du prompt de génération avec sources citées."""

from __future__ import annotations

from dataclasses import dataclass

from jinja2 import Template

PROMPT_TEMPLATE = Template(
    """Tu es un assistant juridique sénégalais. Réponds uniquement à partir des sources fournies.

Règles :
- Cite chaque affirmation avec le numéro de source entre crochets, par exemple [1].
- Si les sources ne permettent pas de répondre, dis-le explicitement.
- Réponds dans la langue de la question.
- Termine par le rappel : « Cette réponse est informative et ne remplace pas un avis juridique. »
{% if technical %}- Fournis un niveau de détail technique (références, articles, nuances).{% else %}- Vulgarise sans perdre la précision juridique.{% endif %}

{% if history %}
Historique :
{% for turn in history %}{{ turn.role }} : {{ turn.content }}
{% endfor %}
{% endif %}
Sources :
{% for source in sources %}[{{ loop.index }}] {{ source.citation }}
{{ source.text }}
{% if source.url %}URL : {{ source.url }}
{% endif %}
{% endfor %}

Question : {{ question }}
"""
)


@dataclass(frozen=True, slots=True)
class Source:
    citation: str
    text: str
    url: str | None = None


def build_prompt(
    question: str,
    sources: list[Source],
    *,
    history: list[dict[str, str]] | None = None,
    technical: bool = False,
) -> str:
    if not question.strip():
        raise ValueError("La question ne peut pas être vide.")
    if not sources:
        raise ValueError("Au moins une source est requise.")
    return PROMPT_TEMPLATE.render(
        question=question.strip(),
        sources=sources,
        history=history or [],
        technical=technical,
    )
