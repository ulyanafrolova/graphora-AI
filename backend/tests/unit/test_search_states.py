"""Every answer says how it searched: no model, an unreachable model, a stale or partial index (specs/023-semantic-search
US3, FR-009, FR-013, FR-017, tasks T032)."""

import dataclasses

from graphora.search.retrieve import retrieve
from search_helpers import HashEmbedder, served_fixture

QUERY = "where are passwords hashed"


def _places(answer):
    return [(h.path, h.start_line, h.kind) for h in answer.hits]


def _broken(setting):
    raise ConnectionError("cannot connect")


def test_no_model():
    served, _, _ = served_fixture()
    answer = retrieve(served, QUERY)
    assert answer.mode == "lexical"
    assert "semantic search not available: no_model" in answer.notes


def test_model_unreachable_at_indexing():
    served, _, _ = served_fixture(embedder=HashEmbedder(fail_after=0))
    answer = retrieve(served, QUERY)
    assert answer.mode == "lexical"
    assert "semantic search not available: model_unavailable: cannot connect" in answer.notes


def test_lexical_hits_are_the_same_whatever_the_model_state():
    none, _, _ = served_fixture()
    failed, _, _ = served_fixture(embedder=HashEmbedder(fail_after=0))
    hybrid, _, _ = served_fixture(embedder=HashEmbedder())
    a = retrieve(none, QUERY)
    b = retrieve(failed, QUERY)
    c = retrieve(hybrid, QUERY, embedder_factory=_broken)  # the query model is down: lexical again
    assert c.mode == "lexical"
    assert _places(a) == _places(b) == _places(c)


def test_stale_chunker():
    served, store, _ = served_fixture()
    store.header = dataclasses.replace(store.header, chunker="chunker@0.9.0")
    assert "index is stale: built with chunker@0.9.0" in retrieve(served, QUERY).notes


def test_stale_for_another_configured_model_still_uses_the_index_model():
    served, _, _ = served_fixture(embedder=HashEmbedder())
    asked = []

    def factory(setting):
        asked.append(setting)
        return HashEmbedder()

    answer = retrieve(served, QUERY, configured_model="ollama:x", embedder_factory=factory)
    assert "index is stale: built with fake:hash" in answer.notes
    assert answer.mode == "hybrid" and asked == ["fake:hash"]


def test_unset_setting_never_makes_an_index_stale():
    served, _, _ = served_fixture(embedder=HashEmbedder())
    answer = retrieve(served, QUERY, configured_model=None, embedder_factory=lambda s: HashEmbedder())
    assert answer.mode == "hybrid"
    assert not any(n.startswith("index is stale") for n in answer.notes)


def test_piece_limit_note():
    served, store, _ = served_fixture()
    store.header = dataclasses.replace(store.header, lexical="partial", files_skipped=3)
    assert "index is partial: piece limit reached, 3 files not indexed" in retrieve(served, QUERY).notes


def test_cache_follows_the_stored_header():
    served, store, analysis = served_fixture()
    first = retrieve(served, QUERY)
    from graphora.search.index import build_index

    build_index(store, served.repository, served.snapshot, analysis.doc, embedder=HashEmbedder())
    again = retrieve(served, QUERY, embedder_factory=lambda s: HashEmbedder())
    assert (first.mode, again.mode) == ("lexical", "hybrid")
