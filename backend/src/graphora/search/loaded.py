"""A search index loaded into memory: pieces, BM25 statistics and the vector matrix (specs/023-semantic-search
research R6, R9, R10)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

from graphora.search import CHUNKER_VERSION
from graphora.search.lexical import Bm25
from graphora.search.terms import parse_terms

if TYPE_CHECKING:
    from graphora.store import SearchHeader, Store, StoredPiece


def index_key(header: SearchHeader) -> tuple:
    return (header.generation, header.chunker, header.embed_model, header.semantic, header.embedded)


def is_stale(header: SearchHeader, configured_model: str | None) -> bool:
    """Another chunker, or a configured embedding model other than the index's; an unset setting never counts."""
    if header.chunker != CHUNKER_VERSION:
        return True
    return bool(configured_model) and configured_model != header.embed_model


@dataclass
class LoadedIndex:
    header: SearchHeader
    pieces: list[StoredPiece]
    terms: list[dict[str, int]]
    bm25: Bm25
    matrix: np.ndarray | None  # rows of embedded pieces, float32, L2-normalised
    matrix_ords: np.ndarray | None

    @property
    def key(self) -> tuple:
        return index_key(self.header)

    @classmethod
    def load(cls, store: Store, repository: str, snapshot: str) -> LoadedIndex | None:
        header = store.get_search_index(repository, snapshot)
        if header is None:
            return None
        rows = store.get_search_pieces(repository, snapshot)
        terms = [parse_terms(r.terms) for r in rows]
        bm25 = Bm25(terms, [(r.path, r.start_line) for r in rows])
        vectors = [(r.ord, r.vector) for r in rows if r.vector is not None]
        matrix = ords = None
        if vectors and header.dimensions:
            matrix = np.frombuffer(b"".join(v for _, v in vectors), dtype=np.float32).reshape(len(vectors), header.dimensions)
            ords = np.array([o for o, _ in vectors], dtype=np.int64)
        pieces = [r if r.vector is None else _without_vector(r) for r in rows]
        return cls(header, pieces, terms, bm25, matrix, ords)


def _without_vector(row: StoredPiece) -> StoredPiece:
    from dataclasses import replace

    return replace(row, vector=None)


def cached(store: Store, repository: str, snapshot: str, cache: dict) -> LoadedIndex | None:
    """The loaded index of (repository, snapshot), reloaded when the stored header changed (research R10)."""
    header = store.get_search_index(repository, snapshot)
    if header is None:
        cache.pop((repository, snapshot), None)
        return None
    found = cache.get((repository, snapshot))
    if found is not None and found.key == index_key(header):
        return found
    loaded = LoadedIndex.load(store, repository, snapshot)
    if loaded is not None:
        cache[(repository, snapshot)] = loaded
    return loaded
