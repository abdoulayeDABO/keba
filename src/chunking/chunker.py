"""Stratégie de chunking : un chunk = un article."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from chunking.overlap_manager import split_long_text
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


@dataclass(frozen=True, slots=True)
class ArticleChunk:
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

    @property
    def embedding_text(self) -> str:
        if self.context_prefix:
            return f"{self.context_prefix}\n{self.text}"
        return self.text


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


def build_context_prefix(metadata: dict[str, Any], article: str) -> str:
    code = str(metadata.get("code") or metadata.get("source") or "Code")
    title = metadata.get("title")
    label = f"{code} — {title}" if title else code
    return f"{label}, article {article}"


def _match_article(line: str) -> tuple[str, str | None] | None:
    match = ARTICLE_RE.match(line)
    if match is None:
        return None
    prefix = match.group("prefix1") or match.group("prefix2")
    number = match.group("num1") or match.group("num2") or ""
    sub = match.group("sub")
    ref = match.group("ref1") or match.group("ref2")
    reference = ref.upper() if ref else None
    return normalize_article(prefix, number, sub, reference), reference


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
    source = str(base_metadata.get("source") or base_metadata.get("code") or "document")
    printed_by_page = {page.page_number: page.printed_page for page in pages}

    chunks: list[ArticleChunk] = []
    current_article: str | None = None
    current_reference: str | None = None
    current_lines: list[tuple[int, str]] = []
    occurrences: dict[str, int] = {}

    def flush() -> None:
        nonlocal current_article, current_reference, current_lines
        if current_article is None or not current_lines:
            current_article = None
            current_reference = None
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
            context_prefix = build_context_prefix(base_metadata, current_article)
            parts = split_long_text(text, max_chars=max_chars, overlap_chars=overlap_chars)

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
                    )
                )

        current_article = None
        current_reference = None
        current_lines = []

    for page in pages:
        if not include_toc and is_toc_page(page.text):
            continue
        for line in page.text.splitlines():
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
