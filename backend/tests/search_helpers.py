"""An in-memory stand-in for the store methods search uses, so search tests run without PostgreSQL
(specs/023-semantic-search tasks T008), and a deterministic fake embedder (T019)."""

from __future__ import annotations

import dataclasses
import hashlib

import numpy as np

from conftest import analyze_fixture
from graphora.adapters.text import text_lines
from graphora.graph import queries
from graphora.mcp.served import Served
from graphora.search.index import build_index
from graphora.search.terms import tokens
from graphora.store import FileText, StoredPiece


class FakeStore:
    def __init__(self, analysis) -> None:
        self.texts = {p: lines for p, data in analysis.contents.items() if (lines := text_lines(p, data)) is not None}
        self.header = None
        self.rows: list[StoredPiece] = []
        self.sha = hashlib.sha256(repr(sorted(self.texts)).encode()).hexdigest()

    def analysis_sha256(self, repository, snapshot):
        return self.sha

    def file_texts(self, repository, snapshot):
        return dict(self.texts)

    def put_search_index(self, repository, snapshot, header, pieces):
        self.header = header
        self.rows = [
            StoredPiece(p.ord, p.path, p.start_line, p.end_line, p.kind, p.name, p.definition_line, p.empty, p.terms,
                        p.text_sha256, None)
            for p in pieces
        ]

    def put_search_vectors(self, repository, snapshot, rows):
        for ord_, vector in rows:
            self.rows[ord_] = dataclasses.replace(self.rows[ord_], vector=vector)

    def update_search_status(self, repository, snapshot, *, semantic, reason, embedded, dimensions, embed_model):
        self.header = dataclasses.replace(self.header, semantic=semantic, reason=reason, embedded=embedded,
                                          dimensions=dimensions, embed_model=embed_model)

    def get_search_index(self, repository, snapshot):
        return self.header

    def get_search_pieces(self, repository, snapshot):
        return list(self.rows)

    def get_file(self, repository, snapshot, path, start=None, end=None):
        lines = self.texts.get(path)
        if lines is None:
            return None
        return FileText(path, True, len(lines), 1 if lines else 0, len(lines), lines)

    def get(self, path):  # verify.TextSource
        return self.get_file("", "", path)


def served_fixture(name="search-app", embedder=None, index=True):
    analysis = analyze_fixture(name)
    store = FakeStore(analysis)
    served = Served(queries.index(analysis.doc), name, store)
    if index:
        build_index(store, name, analysis.doc.snapshot, analysis.doc, embedder=embedder)
    return served, store, analysis


class HashEmbedder:
    """Deterministic vectors: the normalised sum of one pseudo-random vector per term (seeded by its sha256)."""

    def __init__(self, dimensions=64, setting="fake:hash", fail_after=None, error=None):
        self.dimensions = dimensions
        self.setting = setting
        self.calls = 0
        self.inputs: list[list[str]] = []
        self.timeouts: list[float | None] = []
        self.on_batch = None  # called with the batch number before each batch
        self.fail_after = fail_after
        self.error = error or ConnectionError("cannot connect")

    def _vector(self, text):
        v = np.zeros(self.dimensions, dtype=np.float64)
        for term in tokens(text):
            seed = int.from_bytes(hashlib.sha256(term.encode()).digest()[:8], "big")
            v += np.random.default_rng(seed).standard_normal(self.dimensions)
        n = np.linalg.norm(v)
        return (v / n if n else v).tolist()

    def embed_documents(self, texts, timeout=None):
        self.calls += 1
        self.timeouts.append(timeout)
        if self.on_batch is not None:
            self.on_batch(self.calls)
        if self.fail_after is not None and self.calls > self.fail_after:
            raise self.error
        self.inputs.append(list(texts))
        return [self._vector(t) for t in texts]

    def embed_query(self, text):
        return self._vector(text)
