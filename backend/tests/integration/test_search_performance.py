"""Search at scale (specs/023-semantic-search SC-004, SC-005, tasks T045): 5,000 stored files with 4 definitions
each are indexed lexically in 30 s or less, and a search answers in 2 s or less, also over 20,000 vectors."""

import time

import numpy as np
import pytest

from conftest import analyze_dir
from graphora.graph import queries
from graphora.mcp.served import Served
from graphora.search.index import build_index
from graphora.search.loaded import LoadedIndex
from graphora.search.retrieve import _semantic, retrieve
from graphora.store import SearchHeader, StoredPiece

pytestmark = [pytest.mark.slow, pytest.mark.db]

FILES = 5000
WORDS = ["payment", "user", "token", "retry", "email", "order", "cache", "report", "session", "config"]


def _module(n):
    a, b = WORDS[n % 10], WORDS[(n // 10) % 10]
    return "\n".join(
        [f'"""The {a} {b} module {n}."""', "", "import os", ""]
        + [f"def {a}_{b}_{k}_{n}(value):\n    \"\"\"Handle the {a} of a {b}.\"\"\"\n    return os.path.join(value, '{k}')\n"
           for k in range(4)]
    )


def test_lexical_indexing_and_search_at_5000_files(store, tmp_path):
    for n in range(FILES):
        folder = tmp_path / f"pkg{n // 100}"
        folder.mkdir(exist_ok=True)
        (folder / f"m{n}.py").write_text(_module(n), encoding="utf-8")
    analysis = analyze_dir(tmp_path)
    store.put("big", analysis)
    snap = analysis.doc.snapshot

    start = time.monotonic()
    report = build_index(store, "big", snap, analysis.doc)
    assert time.monotonic() - start <= 30  # SC-005
    assert report.pieces == FILES * 5

    served = Served(queries.index(analysis.doc), "big", store)
    retrieve(served, "warm up")  # loads the index once
    start = time.monotonic()
    answer = retrieve(served, "how is a payment token retried")
    assert time.monotonic() - start <= 2  # SC-004
    assert answer.hits


def test_vector_search_over_20000_pieces():
    rows, dims = 20_000, 768
    rng = np.random.default_rng(7)
    matrix = rng.standard_normal((rows, dims)).astype(np.float32)
    matrix /= np.linalg.norm(matrix, axis=1, keepdims=True)
    pieces = [StoredPiece(i, f"f{i // 4}.py", 1 + i % 4, 1 + i % 4, "text", None, None, False, "", "", None) for i in range(rows)]
    header = SearchHeader("g", "chunker@1.0.0", "fake", dims, rows, rows, "available", "available", None, rows // 4, 0)
    index = LoadedIndex(header, pieces, [{}] * rows, None, matrix, np.arange(rows))
    query = rng.standard_normal(dims).tolist()
    start = time.monotonic()
    found = _semantic(index, "q", lambda text: query)
    assert time.monotonic() - start <= 2
    assert len(found) == 100
