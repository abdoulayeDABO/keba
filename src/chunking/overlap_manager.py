"""Chevauchement contrôlé pour les textes longs."""

from __future__ import annotations


def split_long_text(text: str, *, max_chars: int = 2800, overlap_chars: int = 200) -> list[str]:
    """Découpe un texte long en respectant les frontières de ligne/mot."""
    if max_chars <= 0:
        raise ValueError("max_chars doit être strictement positif.")
    if overlap_chars < 0 or overlap_chars >= max_chars:
        raise ValueError("overlap_chars doit être dans [0, max_chars[.")

    if len(text) <= max_chars:
        return [text] if text else []

    parts: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + max_chars, len(text))
        if end < len(text):
            break_at = text.rfind("\n", start, end)
            if break_at <= start:
                break_at = text.rfind(" ", start, end)
            if break_at > start:
                end = break_at
        part = text[start:end].strip()
        if part:
            parts.append(part)
        if end >= len(text):
            break
        start = max(end - overlap_chars, start + 1)
    return parts
