"""Building the index: lexical first, then embeddings in batches with their states (specs/023-semantic-search
research R5, R9, data-model.md § Semantic state rules)."""

import socket

import numpy as np
import pytest

from graphora.search import embed as embed_module
from graphora.search.index import build_index
from graphora.search.limits import EMBED_BATCH, EMBED_REQUEST_SECONDS, MAX_EMBED_CHARS
from graphora.search.retrieve import retrieve
from search_helpers import HashEmbedder, served_fixture


def _build(embedder, **kw):
    served, store, analysis = served_fixture(index=False)
    report = build_index(store, served.repository, served.snapshot, analysis.doc, embedder=embedder, **kw)
    return served, store, report


def test_embeds_every_piece_in_ord_batches():
    embedder = HashEmbedder()
    served, store, report = _build(embedder)
    pieces = store.rows
    assert (report.mode, report.semantic, report.reason, report.dimensions) == ("hybrid", "available", None, 64)
    assert store.header.embedded == len(pieces) == report.pieces and store.header.embed_model == "fake:hash"
    sizes = [len(b) for b in embedder.inputs]
    assert sizes[:-1] == [EMBED_BATCH] * (len(sizes) - 1) and sum(sizes) == len(pieces)
    first = pieces[0]
    assert embedder.inputs[0][0].startswith(f"{first.path} · {first.kind}")
    assert all(len(t) <= MAX_EMBED_CHARS for b in embedder.inputs for t in b)
    for row in pieces:
        v = np.frombuffer(row.vector, dtype=np.float32)
        assert v.shape == (64,) and abs(float(np.linalg.norm(v)) - 1) < 1e-5
    assert all(t is not None and 0 < t <= EMBED_REQUEST_SECONDS for t in embedder.timeouts)


def test_definition_input_holds_name_and_text():
    embedder = HashEmbedder()
    _, store, _ = _build(embedder)
    hashed = [t for b in embedder.inputs for t in b if "definition hash_password" in t]
    assert hashed and "def hash_password(password):" in hashed[0]


def test_time_limit_after_first_batch_is_partial_and_lexical():
    ticks = iter([0.0, 0.0, 100.0, 100.0, 100.0])
    served, store, analysis = served_fixture(index=False)
    original = embed_module.embed_pieces

    def with_clock(*args, **kw):
        return original(*args, clock=lambda: next(ticks), **kw)

    embed_module.embed_pieces, saved = with_clock, original
    try:
        report = build_index(store, served.repository, served.snapshot, analysis.doc, embedder=HashEmbedder(),
                             seconds=50)
    finally:
        embed_module.embed_pieces = saved
    assert (report.semantic, report.reason, report.mode) == ("partial", "time_limit", "lexical")
    assert store.header.embedded == EMBED_BATCH
    assert "index is partial: 32 of" in " ".join(retrieve(served, "password").notes)


def test_no_time_at_all_is_not_available():
    _, store, report = _build(HashEmbedder(), seconds=0)
    assert (report.semantic, report.reason, store.header.embedded) == ("not_available", "time_limit", 0)


def test_model_error_keeps_the_lexical_index():
    served, store, report = _build(HashEmbedder(fail_after=0))
    assert (report.semantic, report.reason, report.mode) == ("not_available", "model_unavailable: cannot connect", "lexical")
    assert store.rows and retrieve(served, "password").hits


def test_request_timeout_is_a_time_limit():
    _, _, report = _build(HashEmbedder(fail_after=1, error=TimeoutError("read timeout")))
    assert (report.semantic, report.reason) == ("partial", "time_limit")


def test_stop_signal_between_batches():
    calls = iter([False, True])
    _, _, report = _build(HashEmbedder(), stopped=lambda: next(calls))
    assert (report.semantic, report.reason) == ("partial", "stopped")


def test_status_while_embedding_is_lexical_with_a_note():
    served, store, analysis = served_fixture(index=False)
    seen = []
    embedder = HashEmbedder()
    embedder.on_batch = lambda n: seen.append((store.header.semantic, retrieve(served, "password")))
    build_index(store, served.repository, served.snapshot, analysis.doc, embedder=embedder)
    semantic, answer = seen[1]
    assert semantic == "embedding" and answer.mode == "lexical"
    assert "semantic index is being built" in answer.notes


def test_without_a_model_nothing_is_contacted(monkeypatch):
    def deny(*a, **k):
        raise AssertionError("network access")

    monkeypatch.setattr(socket.socket, "connect", deny)
    monkeypatch.setattr(socket, "create_connection", deny)
    served, _, report = _build(None)
    assert (report.mode, report.reason) == ("lexical", "no_model")
    assert retrieve(served, "password").hits


@pytest.mark.parametrize("setting", ["nonsense", "ollama:", ":model"])
def test_malformed_setting(setting):
    with pytest.raises(embed_module.EmbedUnavailable):
        embed_module.embedder_from_setting(setting)
