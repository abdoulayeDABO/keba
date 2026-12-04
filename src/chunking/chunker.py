"""Stratégie de chunking : un chunk = un article."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from chunking.overlap_manager import split_long_text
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

DOT_LEADER_RE = re.compile(r"\.{4,}")
TOC_HEADINGS = {"sommaire", "table des matieres", "table des matières", "sommaire general"}


@dataclass(frozen=True, slots=True)
class ArticleChunk:
    chunk_id: str
    article: str
    text: str
    pdf_page_start: int
    pdf_page_end: int
    metadata: dict[str, Any] = field(default_factory=dict)


def normalize_article(prefix: str | None, number: str, sub: str | None, ref: str | None) -> str:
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


def is_toc_page(text: str) -> bool:
    lines = [line.strip().lower() for line in text.splitlines() if line.strip()]
    if any(line in TOC_HEADINGS for line in lines):
        return True
    return sum(1 for line in lines if DOT_LEADER_RE.search(line)) >= 5


def _match_article(line: str) -> str | None:
    if DOT_LEADER_RE.search(line):
        return None
    match = ARTICLE_RE.match(line)
    if match is None:
        return None
    prefix = match.group("prefix1") or match.group("prefix2")
    number = match.group("num1") or match.group("num2") or ""
    sub = match.group("sub")
    ref = match.group("ref1") or match.group("ref2")
    return normalize_article(prefix, number, sub, ref)


def chunk_by_article(
    pages: list[PageText],
    metadata: dict[str, Any] | None = None,
    *,
    include_toc: bool = False,
    max_chars: int = 2800,
    overlap_chars: int = 200,
) -> list[ArticleChunk]:
    """Découpe le texte en chunks dont chacun démarre à un titre d'article."""
    base_metadata = dict(metadata or {})
    source = str(base_metadata.get("source", "document"))
    chunks: list[ArticleChunk] = []
    current_article: str | None = None
    current_lines: list[tuple[int, str]] = []

    def flush() -> None:
        nonlocal current_article, current_lines
        if current_article is None or not current_lines:
            current_article = None
            current_lines = []
            return
        text = "\n".join(line for _, line in current_lines).strip()
        if text:
            page_start = current_lines[0][0]
            page_end = current_lines[-1][0]
            parts = split_long_text(text, max_chars=max_chars, overlap_chars=overlap_chars)
            for index, part in enumerate(parts):
                suffix = "" if len(parts) == 1 else f":{index}"
                chunks.append(
                    ArticleChunk(
                        chunk_id=f"{source}:{current_article}:{page_start}{suffix}",
                        article=current_article,
                        text=part,
                        pdf_page_start=page_start,
                        pdf_page_end=page_end,
                        metadata=dict(base_metadata),
                    )
                )
        current_article = None
        current_lines = []

    for page in pages:
        if not include_toc and is_toc_page(page.text):
            continue
        for line in page.text.splitlines():
            article = _match_article(line)
            if article is not None:
                flush()
                current_article = article
                current_lines = [(page.page_number, line)]
            elif current_article is not None:
                current_lines.append((page.page_number, line))
    flush()
    return chunks
