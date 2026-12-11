"""Index BM25 local avec tokenisation et racinisation françaises simples."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from retrieval.retriever import SearchResult

STOPWORDS = {
    "a",
    "au",
    "aux",
    "avec",
    "ce",
    "ces",
    "dans",
    "de",
    "des",
    "du",
    "elle",
    "en",
    "et",
    "eux",
    "il",
    "je",
    "la",
    "le",
    "les",
    "leur",
    "lui",
    "mais",
    "me",
    "même",
    "mes",
    "moi",
    "mon",
    "ne",
    "nos",
    "notre",
    "nous",
    "on",
    "ou",
    "par",
    "pas",
    "pour",
    "qu",
    "que",
    "qui",
    "sa",
    "se",
    "ses",
    "son",
    "sur",
    "ta",
    "te",
    "tes",
    "toi",
    "ton",
    "tu",
    "un",
    "une",
    "vos",
    "votre",
    "vous",
}

SUFFIXES = (
    "issements",
    "issement",
    "ements",
    "ement",
    "ations",
    "ation",
    "iques",
    "ique",
    "euses",
    "euse",
    "eurs",
    "eur",
    "aux",
    "ales",
    "ale",
    "es",
    "s",
    "e",
)

TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)


def stem(word: str) -> str:
    """Réduit un mot à sa racine en retirant un suffixe français simple."""
    for suffix in SUFFIXES:
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[: -len(suffix)]
    return word


def tokenize(text: str) -> list[str]:
    """Découpe un texte en tokens racinisés en retirant les mots vides."""
    return [
        stem(word)
        for word in TOKEN_RE.findall(text.lower())
        if word not in STOPWORDS and len(word) > 1
    ]


class BM25Index:
    """Index BM25 en mémoire pour la recherche lexicale de passages."""

    def __init__(self, *, k1: float = 1.5, b: float = 0.75) -> None:
        """Initialise l'index avec les paramètres BM25 donnés."""
        self._k1 = k1
        self._b = b
        self._chunk_ids: list[str] = []
        self._texts: list[str] = []
        self._payloads: list[dict[str, Any]] = []
        self._tokens: list[list[str]] = []
        self._bm25: Any | None = None

    def __len__(self) -> int:
        """Retourne le nombre de documents indexés."""
        return len(self._chunk_ids)

    def add(
        self,
        chunk_id: str,
        text: str,
        payload: dict[str, Any] | None = None,
    ) -> None:
        """Ajoute un document à l'index."""
        self._chunk_ids.append(chunk_id)
        self._texts.append(text)
        self._payloads.append(dict(payload or {}))
        self._tokens.append(tokenize(text))
        self._bm25 = None

    def add_many(self, documents: list[dict[str, Any]]) -> None:
        """Ajoute plusieurs documents décrits par des dictionnaires."""
        for document in documents:
            self.add(
                str(document["chunk_id"]),
                str(document["text"]),
                document.get("payload") or {},
            )

    def build(self) -> None:
        """Construit l'index BM25 à partir des documents ajoutés."""
        if not self._tokens:
            self._bm25 = None
            return
        try:
            from rank_bm25 import BM25Okapi
        except ImportError as exc:
            raise RuntimeError(
                "Le paquet 'rank-bm25' est requis : pip install rank-bm25"
            ) from exc
        self._bm25 = BM25Okapi(self._tokens, k1=self._k1, b=self._b)

    def search(self, query: str, top_k: int = 5) -> list[SearchResult]:
        """Recherche les passages les plus pertinents pour une requête."""
        if top_k <= 0 or not self._tokens:
            return []
        if self._bm25 is None:
            self.build()
        query_tokens = tokenize(query)
        if not query_tokens:
            return []

        scores = self._bm25.get_scores(query_tokens)  # type: ignore[union-attr]
        ranked = sorted(range(len(scores)), key=lambda index: scores[index], reverse=True)
        query_set = set(query_tokens)
        results: list[SearchResult] = []
        for index in ranked:
            score = float(scores[index])
            if score < 0:
                continue
            if score == 0 and not query_set.intersection(self._tokens[index]):
                continue
            results.append(
                SearchResult(
                    chunk_id=self._chunk_ids[index],
                    score=score,
                    payload=dict(self._payloads[index]),
                )
            )
            if len(results) >= top_k:
                break
        return results

    def save(self, path: str | Path) -> None:
        """Sérialise l'index en JSON à l'emplacement donné."""
        payload = {
            "k1": self._k1,
            "b": self._b,
            "documents": [
                {
                    "chunk_id": chunk_id,
                    "text": text,
                    "payload": document_payload,
                }
                for chunk_id, text, document_payload in zip(
                    self._chunk_ids, self._texts, self._payloads, strict=True
                )
            ],
        }
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    @classmethod
    def load(cls, path: str | Path) -> BM25Index:
        """Charge un index BM25 depuis un fichier JSON."""
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        index = cls(k1=float(raw.get("k1", 1.5)), b=float(raw.get("b", 0.75)))
        index.add_many(list(raw.get("documents", [])))
        return index
