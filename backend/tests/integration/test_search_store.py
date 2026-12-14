"""The search index in the store (specs/023-semantic-search data-model.md § Store tables, research R9)."""

from __future__ import annotations

import dataclasses

import numpy as np
import pytest

from conftest import analyze_fixture
from graphora.search import CHUNKER_VERSION
from graphora.search.chunk import pieces
from graphora.store import SearchHeader, Store

pytestmark = pytest.mark.db


def _stored(store, name="search-app"):
    analysis = analyze_fixture(name)
    store.put(name, analysis)
    return name, analysis.doc.snapshot, analysis


def _header(store, repo, snap, found, stats, **changes):
    header = SearchHeader(
        generation=store.analysis_sha256(repo, snap), chunker=CHUNKER_VERSION, embed_model="", dimensions=None,
        pieces=len(found), embedded=0, lexical=stats.lexical, semantic="not_available", reason="no_model",
        files_indexed=stats.files_indexed, files_skipped=stats.files_skipped,
    )
    return dataclasses.replace(header, **changes)


def _build(store, repo, snap, analysis):
    found, stats = pieces(analysis.doc, store.file_texts(repo, snap))
    store.put_search_index(repo, snap, _header(store, repo, snap, found, stats), found)
    return found


def test_index_round_trips_in_ord_order(store):
    repo, snap, analysis = _stored(store)
    found = _build(store, repo, snap, analysis)
    header = store.get_search_index(repo, snap)
    assert header.generation == store.analysis_sha256(repo, snap) and header.chunker == CHUNKER_VERSION
    assert header.pieces == len(found) > 20
    rows = store.get_search_pieces(repo, snap)
    assert [r.ord for r in rows] == list(range(len(found)))
    first = found[0]
    assert (rows[0].path, rows[0].start_line, rows[0].kind, rows[0].empty) == (
        first.path, first.start_line, first.kind, first.empty
    )
    definition = next(r for r in rows if r.kind == "definition")
    assert definition.definition_line == definition.start_line
    assert all(r.vector is None for r in rows)


def test_file_texts_hold_every_stored_text_file(store):
    repo, snap, analysis = _stored(store)
    texts = store.file_texts(repo, snap)
    assert "docs/setup.md" in texts and "app/auth/passwords.py" in texts
    assert texts["app/auth/passwords.py"][9] == "def hash_password(password):"


def test_vectors_round_trip_as_float32(store):
    repo, snap, analysis = _stored(store)
    _build(store, repo, snap, analysis)
    vector = np.array([0.6, 0.8], dtype=np.float32)
    store.put_search_vectors(repo, snap, [(0, vector.tobytes())])
    store.update_search_status(repo, snap, semantic="partial", reason="time_limit", embedded=1, dimensions=2,
                               embed_model="ollama:x")
    rows = store.get_search_pieces(repo, snap)
    assert np.array_equal(np.frombuffer(rows[0].vector, dtype=np.float32), vector)
    header = store.get_search_index(repo, snap)
    assert (header.semantic, header.reason, header.embedded, header.dimensions, header.embed_model) == (
        "partial", "time_limit", 1, 2, "ollama:x"
    )


def test_rebuild_replaces_and_delete_removes(store):
    repo, snap, analysis = _stored(store)
    _build(store, repo, snap, analysis)
    _build(store, repo, snap, analysis)
    assert store.get_search_index(repo, snap).pieces == len(store.get_search_pieces(repo, snap))
    store.delete_search_index(repo, snap)
    assert store.get_search_index(repo, snap) is None and store.get_search_pieces(repo, snap) == []


def test_two_builds_give_identical_rows(store):
    repo, snap, analysis = _stored(store)
    _build(store, repo, snap, analysis)
    first = store.get_search_pieces(repo, snap)
    _build(store, repo, snap, analysis)
    assert store.get_search_pieces(repo, snap) == first


def test_replacing_the_analysis_drops_its_index(store):
    repo, snap, analysis = _stored(store)
    _build(store, repo, snap, analysis)
    changed = dataclasses.replace(analysis, warnings=("a new warning",))
    store._conn.execute("UPDATE analyses SET extractors = '{}' WHERE repository = %s", (repo,))  # not reusable
    assert store.put(repo, changed).action == "replaced"
    assert store.get_search_index(repo, snap) is None


def test_open_adds_the_tables_and_keeps_store_version_1(database_url, store):
    store._conn.execute("DROP TABLE search_pieces, search_indexes")
    again = Store.open(database_url)
    try:
        assert again._conn.execute("SELECT value FROM store_meta WHERE key = 'store_version'").fetchone() == ("1",)
        assert again.get_search_index("x", "content:" + "0" * 16) is None
    finally:
        again.close()


def test_pipeline_indexes_after_storing_and_never_fails_the_analysis(store, monkeypatch):
    from conftest import FIXTURES
    from graphora.ingest.source import LocalSource
    from graphora.ingest.walk import Deadline
    from graphora.pipeline import PipelineLimits, run_pipeline
    from graphora.search import index as index_module

    stages = []
    source = LocalSource(FIXTURES / "search-app" / "repo")
    result = run_pipeline(source, PipelineLimits(), store, Deadline(300), stages.append, history=False)
    assert stages[-2:] == ["storing", "indexing"]
    assert (result.index.mode, result.index.semantic, result.index.reason) == ("lexical", "not_available", "no_model")
    assert result.index.line().startswith(f"indexed {result.index.pieces:,} pieces of 25 files (lexical")
    header = store.get_search_index(result.analysis.repository, result.analysis.snapshot)
    assert header.pieces == result.index.pieces and header.generation == store.analysis_sha256(
        result.analysis.repository, result.analysis.snapshot)

    skipped = run_pipeline(source, PipelineLimits(), store, Deadline(300), stages.append, history=False, index=False)
    assert skipped.index is None

    store.delete_search_index(result.analysis.repository, result.analysis.snapshot)
    store._conn.execute("UPDATE analyses SET extractors = '{}'")  # force a replace, then a failing indexer
    monkeypatch.setattr(index_module, "pieces", lambda doc, texts: 1 / 0)
    failed = run_pipeline(source, PipelineLimits(), store, Deadline(300), stages.append, history=False)
    assert failed.action == "replaced"
    assert failed.index.semantic == "not_available" and failed.index.reason.startswith("error: ZeroDivisionError")
