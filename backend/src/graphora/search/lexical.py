"""BM25 over the stored terms of the pieces (specs/023-semantic-search research R4). Plain Python, no model."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

K1 = 1.2
B = 0.75


class Bm25:
    def __init__(self, docs: Sequence[Mapping[str, int]], keys: Sequence[tuple[str, int]]) -> None:
        self._docs = docs
        self._keys = keys
        self._lengths = [sum(d.values()) for d in docs]
        self._avg = (sum(self._lengths) / len(docs)) if docs else 0.0
        self._postings: dict[str, list[int]] = {}
        for i, doc in enumerate(docs):
            for term in doc:
                self._postings.setdefault(term, []).append(i)

    def known(self, term: str) -> bool:
        return term in self._postings

    def rank(self, terms: Sequence[str], top: int) -> list[tuple[int, float]]:
        """(piece index, score) with score > 0, by score, then path, then first line."""
        n = len(self._docs)
        scores: dict[int, float] = {}
        for term in sorted(set(terms)):
            hits = self._postings.get(term)
            if not hits:
                continue
            idf = math.log(1 + (n - len(hits) + 0.5) / (len(hits) + 0.5))
            for i in hits:
                tf = self._docs[i][term]
                norm = K1 * (1 - B + B * self._lengths[i] / self._avg)
                scores[i] = scores.get(i, 0.0) + idf * tf * (K1 + 1) / (tf + norm)
        ranked = sorted(scores.items(), key=lambda item: (-round(item[1], 9), self._keys[item[0]], item[0]))
        return ranked[:top]

    def idf(self, term: str) -> float:
        hits = self._postings.get(term)
        if not hits:
            return 0.0
        n = len(self._docs)
        return math.log(1 + (n - len(hits) + 0.5) / (len(hits) + 0.5))
