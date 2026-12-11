"""Stratégie de chunking : un chunk = un article, une annexe ou un tableau."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from chunking.overlap_manager import split_long_text, split_long_text_by_tokens
from ingestion.cleaner import is_toc_page
from ingestion.loader import PageText

ARTICLE_RE = re.compile(
    r"""^\s*(?:ARTICLE|Article|ART\.?|Art\.?)\s+
        (?:
            (?:(?P<prefix1>L|LO|R|D)\.\s*)?
            (?P<num1>premier|\d+)\s*-\s*(?P<sub>\d+)
            (?:\s+(?P<ref1>AU/[A-Za-z]+))?
          |
            (?:(?P<prefix2>L|LO|R|D)\.\s*)?
            (?P<num2>premier|\d+(?:\s*(?:er|bis|ter))?)
            (?:\s+(?P<ref2>AU/[A-Za-z]+))?
            (?=\s*(?:[.\-–—:(]|$))
        )
    """,
    re.IGNORECASE | re.VERBOSE,
)

HIERARCHY_RE = re.compile(
    r"^\s*(LIVRE|TITRE|CHAPITRE|SECTION)\s+(.+?)\s*$",
)

ANNEXE_RE = re.compile(r"^ANNEXE\b", re.IGNORECASE)
TABLE_RE = re.compile(r"^(?:TABLEAU|TABLE)\b", re.IGNORECASE)

ARTICLE_KEYWORD_RE = re.compile(
    r"^\s*(?:ARTICLE|Article|ART\.?|Art\.?)\s*$", re.IGNORECASE
)
ARTICLE_NUMBER_START_RE = re.compile(
    r"^\s*(?:(?:L|LO|R|D)\.\s*)?(?:premier|\d)", re.IGNORECASE
)


def _join_split_article_headers(lines: list[str]) -> list[str]:
    """Recolle « Article » et son numéro quand l'extraction les sépare."""
    joined: list[str] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        if (
            ARTICLE_KEYWORD_RE.match(line)
            and index + 1 < len(lines)
            and ARTICLE_NUMBER_START_RE.match(lines[index + 1])
        ):
            joined.append(f"{line.strip()} {lines[index + 1].strip()}")
            index += 2
            continue
        joined.append(line)
        index += 1
    return joined

HIERARCHY_RESET: dict[str, tuple[str, ...]] = {
    "livre": ("titre", "chapitre", "section"),
    "titre": ("chapitre", "section"),
    "chapitre": ("section",),
    "section": (),
}


@dataclass(frozen=True, slots=True)
class ArticleChunk:
    """Chunk issu du découpage par article, annexe ou tableau."""
    chunk_id: str
    article: str
    text: str
    pdf_page_start: int
    pdf_page_end: int
    metadata: dict[str, Any] = field(default_factory=dict)
    reference: str | None = None
    occurrence: int = 1
    parent_id: str | None = None
    chunk_index: int = 0
    printed_page_start: int | None = None
    printed_page_end: int | None = None
    context_prefix: str = ""
    livre: str | None = None
    titre: str | None = None
    chapitre: str | None = None
    section: str | None = None
    chunk_type: str = "article"

    @property
    def embedding_text(self) -> str:
        """Texte à vectoriser, préfixé par le contexte quand il existe."""
        if self.context_prefix:
            return f"{self.context_prefix}\n{self.text}"
        return self.text


def normalize_article(prefix: str | None, number: str, sub: str | None, ref: str | None) -> str:
    """Construit la clé normalisée d'un article à partir de ses composants."""
    num = re.sub(r"\s+", "", number.strip().lower())
    if num == "premier":
        num = "1"
    num = re.sub(r"^(\d+)er$", r"\1", num)
    if sub:
        num = f"{num}-{sub}"
    key = f"{(prefix or '').upper()}.{num}" if prefix else num
    if ref:
        key = f"{key}@{ref.upper()}"
    return key


def build_context_prefix(
    metadata: dict[str, Any],
    article: str,
    chunk_type: str = "article",
) -> str:
    """Construit le préfixe de contexte (code, titre, article) d'un chunk."""
    code = str(metadata.get("code") or metadata.get("source") or "Code")
    if chunk_type != "article":
        return f"{code} — {article}"
    title = metadata.get("title")
    label = f"{code} — {title}" if title else code
    return f"{label}, article {article}"


def _match_article(line: str) -> tuple[str, str | None] | None:
    """Détecte un en-tête d'article et renvoie sa clé et sa référence."""
    match = ARTICLE_RE.match(line)
    if match is None:
        return None
    prefix = match.group("prefix1") or match.group("prefix2")
    number = match.group("num1") or match.group("num2") or ""
    sub = match.group("sub")
    ref = match.group("ref1") or match.group("ref2")
    reference = ref.upper() if ref else None
    return normalize_article(prefix, number, sub, reference), reference


def _match_hierarchy(line: str) -> tuple[str, str] | None:
    """Détecte un niveau hiérarchique (livre, titre, chapitre, section)."""
    match = HIERARCHY_RE.match(line)
    if match is None:
        return None
    kind = match.group(1).lower()
    value = re.sub(r"\s+", " ", match.group(2)).strip()
    if not value or len(value) > 120:
        return None
    return kind, f"{kind.upper()} {value}"


def _match_special_section(line: str) -> tuple[str, str] | None:
    """Détecte une annexe ou un tableau et renvoie son type et son libellé."""
    stripped = line.strip()
    if ANNEXE_RE.match(stripped):
        return "annexe", stripped[:120]
    if TABLE_RE.match(stripped):
        return "tableau", stripped[:120]
    return None


def chunk_by_article(
    pages: list[PageText],
    metadata: dict[str, Any] | None = None,
    *,
    include_toc: bool = False,
    max_tokens: int = 700,
    overlap_tokens: int = 80,
    max_chars: int | None = None,
    overlap_chars: int = 200,
) -> list[ArticleChunk]:
    """Découpe le texte en chunks d'article, d'annexe ou de tableau."""
    base_metadata = dict(metadata or {})
    source = str(base_metadata.get("source") or base_metadata.get("code") or "document")
    printed_by_page = {page.page_number: page.printed_page for page in pages}

    chunks: list[ArticleChunk] = []
    current_article: str | None = None
    current_reference: str | None = None
    current_type = "article"
    current_lines: list[tuple[int, str]] = []
    occurrences: dict[str, int] = {}
    hierarchy: dict[str, str | None] = {
        "livre": None,
        "titre": None,
        "chapitre": None,
        "section": None,
    }

    def flush() -> None:
        """Finalise l'article courant en un ou plusieurs chunks."""
        nonlocal current_article, current_reference, current_type, current_lines
        if current_article is None or not current_lines:
            current_article = None
            current_reference = None
            current_type = "article"
            current_lines = []
            return

        text = "\n".join(line for _, line in current_lines).strip()
        if text:
            page_start = current_lines[0][0]
            page_end = current_lines[-1][0]
            occurrences[current_article] = occurrences.get(current_article, 0) + 1
            occurrence = occurrences[current_article]
            parent_id = f"{source}:{current_article}:{occurrence}"
            printed_page_start = printed_by_page.get(page_start)
            printed_page_end = printed_by_page.get(page_end)
            context_prefix = build_context_prefix(
                base_metadata, current_article, current_type
            )
            if max_chars is not None:
                parts = split_long_text(
                    text, max_chars=max_chars, overlap_chars=overlap_chars
                )
            else:
                parts = split_long_text_by_tokens(
                    text, max_tokens=max_tokens, overlap_tokens=overlap_tokens
                )

            chunk_metadata = dict(base_metadata)
            chunk_metadata.update(
                {
                    "article": current_article,
                    "reference": current_reference,
                    "occurrence": occurrence,
                    "pdf_page_start": page_start,
                    "pdf_page_end": page_end,
                    "printed_page_start": printed_page_start,
                    "printed_page_end": printed_page_end,
                    "livre": hierarchy["livre"],
                    "titre": hierarchy["titre"],
                    "chapitre": hierarchy["chapitre"],
                    "section": hierarchy["section"],
                    "type": current_type,
                }
            )

            for index, part in enumerate(parts):
                chunks.append(
                    ArticleChunk(
                        chunk_id=f"{parent_id}:{index}",
                        article=current_article,
                        text=part,
                        pdf_page_start=page_start,
                        pdf_page_end=page_end,
                        metadata=chunk_metadata,
                        reference=current_reference,
                        occurrence=occurrence,
                        parent_id=parent_id,
                        chunk_index=index,
                        printed_page_start=printed_page_start,
                        printed_page_end=printed_page_end,
                        context_prefix=context_prefix,
                        livre=hierarchy["livre"],
                        titre=hierarchy["titre"],
                        chapitre=hierarchy["chapitre"],
                        section=hierarchy["section"],
                        chunk_type=current_type,
                    )
                )

        current_article = None
        current_reference = None
        current_type = "article"
        current_lines = []

    for page in pages:
        if not include_toc and is_toc_page(page.text):
            continue
        for line in _join_split_article_headers(page.text.splitlines()):
            special = _match_special_section(line)
            if special is not None:
                flush()
                current_type, current_article = special
                current_lines = [(page.page_number, line)]
                continue

            hierarchy_match = _match_hierarchy(line)
            if hierarchy_match is not None:
                flush()
                kind, label = hierarchy_match
                hierarchy[kind] = label
                for child in HIERARCHY_RESET[kind]:
                    hierarchy[child] = None
                continue

            matched = _match_article(line)
            if matched is not None:
                article, reference = matched
                flush()
                current_article = article
                current_reference = reference
                current_lines = [(page.page_number, line)]
            elif current_article is not None:
                current_lines.append((page.page_number, line))
    flush()
    return chunks
