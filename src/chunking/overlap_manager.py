"""Chevauchement contrôlé pour les textes longs."""

from __future__ import annotations

from typing import Any

_ENCODER: Any | None = None


def _get_encoder() -> Any | None:
    """Retourne l'encodeur tiktoken en cache, ou None s'il est absent."""
    global _ENCODER
    if _ENCODER is None:
        try:
            import tiktoken
        except ImportError:
            return None
        _ENCODER = tiktoken.get_encoding("cl100k_base")
    return _ENCODER


def count_tokens(text: str) -> int:
    """Compte les tokens avec tiktoken, sinon approxime (4 caractères/token)."""
    encoder = _get_encoder()
    if encoder is not None:
        return len(encoder.encode(text))
    return max(1, len(text) // 4)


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


def split_long_text_by_tokens(
    text: str,
    *,
    max_tokens: int = 700,
    overlap_tokens: int = 80,
) -> list[str]:
    """Découpe un texte long en tokens, avec chevauchement."""
    if max_tokens <= 0:
        raise ValueError("max_tokens doit être strictement positif.")
    if overlap_tokens < 0 or overlap_tokens >= max_tokens:
        raise ValueError("overlap_tokens doit être dans [0, max_tokens[.")

    encoder = _get_encoder()
    if encoder is None:
        return split_long_text(
            text,
            max_chars=max_tokens * 4,
            overlap_chars=overlap_tokens * 4,
        )

    tokens = encoder.encode(text)
    if len(tokens) <= max_tokens:
        return [text] if text else []

    parts: list[str] = []
    start = 0
    while start < len(tokens):
        end = min(start + max_tokens, len(tokens))
        part = encoder.decode(tokens[start:end]).strip()
        if part:
            parts.append(part)
        if end >= len(tokens):
            break
        start = max(end - overlap_tokens, start + 1)
    return parts
