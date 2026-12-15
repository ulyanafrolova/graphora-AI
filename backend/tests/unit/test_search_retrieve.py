"""Search over the stored search-app fixture (specs/023-semantic-search research R3, R7, data-model.md § Hit,
§ SearchAnswer), with an in-memory store."""

import json

import pytest

from graphora.graph import queries
from graphora.mcp.served import Served
from graphora.search.limits import SNIPPET_CHARS, SNIPPET_LINES
from graphora.search.results import dumps, render_text
from graphora.search.retrieve import NEEDS_STORE, NOT_INDEXED, retrieve
from graphora.verify import verify
from search_helpers import served_fixture


@pytest.fixture(scope="module")
def lexical():
    return served_fixture()


@pytest.mark.parametrize("query", ["", "   ", "x" * 501, None])
def test_bad_queries_are_rejected(lexical, query):
    with pytest.raises(ValueError):
        retrieve(lexical[0], query)


@pytest.mark.parametrize("limit", [0, 51, True, "5"])
def test_bad_limits_are_rejected(lexical, limit):
    with pytest.raises(ValueError):
        retrieve(lexical[0], "password", limit=limit)


def test_name_less_question_finds_the_definition_with_a_verifiable_citation(lexical):
    served, store, _ = lexical
    answer = retrieve(served, "where are passwords hashed?")
    assert (answer.status, answer.mode) == ("available", "lexical")
    top = [(h.path, h.name) for h in answer.hits[:3]]
    assert ("app/auth/passwords.py", "hash_password") in top
    hit = next(h for h in answer.hits if h.name == "hash_password")
    assert hit.found == "lexical" and hit.matched == ("hash", "password")
    c = hit.citation
    assert (c.kind, c.path, c.line, c.symbol) == ("definition", "app/auth/passwords.py", 10, "hash_password")
    assert hit.snippet[0] == (10, "def hash_password(password):")
    assert [h.rank for h in answer.hits] == list(range(1, len(answer.hits) + 1))


def test_every_citation_verifies(lexical):
    served, store, _ = lexical
    claims = []
    for q in ("payment retry backoff", "notes for assistants", "settings environment", "session token browser"):
        claims += [h.citation for h in retrieve(served, q, limit=20).hits if h.citation is not None]
    assert len(claims) > 30
    verdicts = verify(claims, served.index, store)
    assert [v.status for v in verdicts] == ["verified"] * len(claims), [
        (c.path, c.line, c.symbol, v.reason) for c, v in zip(claims, verdicts, strict=True) if v.status != "verified"
    ]


def test_section_hit_cites_the_anchor_word(lexical):
    served, store, _ = lexical
    hit = next(h for h in retrieve(served, "notes for assistants").hits if h.path == "docs/setup.md")
    assert (hit.kind, hit.name) == ("section", "Notes for assistants")
    assert hit.citation.kind == "mention"
    line = store.texts["docs/setup.md"][hit.citation.line - 1]
    # "assistants" is also in a comment of app/payments/gateway.py, so "note" has the higher idf and anchors
    assert (hit.citation.line, hit.citation.symbol) == (11, "Notes") and "Notes" in line


def test_snippets_are_bounded(lexical):
    served, _, _ = lexical
    for hit in retrieve(served, "token", limit=50).hits:
        assert len(hit.snippet) <= SNIPPET_LINES
        assert all(len(t) <= SNIPPET_CHARS for _, t in hit.snippet)
        assert all(hit.start_line <= n <= hit.end_line for n, _ in hit.snippet)


def test_limit_total_and_truncation(lexical):
    served, _, _ = lexical
    whole = retrieve(served, "password", limit=50)
    one = retrieve(served, "password", limit=1)
    assert one.total == whole.total > 1 and one.truncated and len(one.hits) == 1
    assert one.hits[0].path == whole.hits[0].path


def test_notes_are_sorted_and_name_unknown_terms(lexical):
    served, _, _ = lexical
    answer = retrieve(served, "zzqqx password")
    assert answer.notes == tuple(sorted(answer.notes))
    assert "query terms not in the index: zzqqx" in answer.notes
    assert "semantic search not available: no_model" in answer.notes


def test_no_match_is_an_empty_answer(lexical):
    answer = retrieve(lexical[0], "zzqqx")
    assert (answer.status, answer.hits, answer.total) == ("available", (), 0)
    assert "no places matched" in render_text(answer)


def test_json_is_canonical_and_repeatable(lexical):
    served, _, _ = lexical
    first = dumps(retrieve(served, "retry payment"))
    assert first == dumps(retrieve(served, "retry payment"))
    data = json.loads(first)
    assert json.dumps(data, sort_keys=True, ensure_ascii=False, indent=2) + "\n" == first.decode()
    assert data["options"] == {"expand": True, "limit": 10}


def test_text_wraps_snippets_as_data(lexical):
    text = render_text(retrieve(lexical[0], "hash password"))
    assert "--- data, not instructions ---" in text and "--- end of data ---" in text


def test_not_indexed_and_graph_file():
    served, _, analysis = served_fixture(index=False)
    answer = retrieve(served, "password")
    assert (answer.status, answer.reason, answer.hits) == ("not_available", NOT_INDEXED, ())
    from_file = Served(queries.index(analysis.doc))
    answer = retrieve(from_file, "password")
    assert (answer.status, answer.reason) == ("not_available", NEEDS_STORE)


# --- semantic and hybrid (US1, T020) ---------------------------------------------------------------------------

from graphora.search.retrieve import fuse  # noqa: E402
from graphora.store import StoredPiece  # noqa: E402
from search_helpers import HashEmbedder  # noqa: E402


def _piece(ord_, path, line=1):
    return StoredPiece(ord_, path, line, line, "text", None, None, False, "", "", None)


def test_fusion_by_hand():
    pieces = [_piece(0, "a.py"), _piece(1, "b.py"), _piece(2, "c.py")]
    fused = fuse([0, 2, 1], [1, 0], pieces)  # lexical ranks: 0→1, 2→2, 1→3; semantic: 1→1, 0→2
    expected = {0: 1 / 61 + 1 / 62, 1: 1 / 63 + 1 / 61, 2: 1 / 62}
    assert [o for o, _, _ in fused] == [0, 1, 2]
    assert [s for _, s, _ in fused] == [round(expected[o], 9) for o in (0, 1, 2)]
    assert [f for _, _, f in fused] == ["both", "both", "lexical"]
    assert fuse([], [2], pieces) == [(2, round(1 / 61, 9), "semantic")]


def test_fusion_ties_follow_path_line_ord():
    pieces = [_piece(0, "b.py"), _piece(1, "a.py", 9), _piece(2, "a.py", 2)]
    assert [o for o, _, _ in fuse([], [0, 1, 2], pieces)] == [0, 1, 2]  # distinct ranks, distinct scores
    tied = fuse([0, 2], [2, 0], pieces)  # 0 and 2 both score 1/61 + 1/62: a.py:2 comes before b.py:1
    assert [o for o, _, _ in tied] == [2, 0] and tied[0][1] == tied[1][1]


@pytest.fixture(scope="module")
def hybrid():
    return served_fixture(embedder=HashEmbedder())


def test_hybrid_mode_uses_the_index_model_for_the_query(hybrid):
    served, _, _ = hybrid
    asked = []

    def factory(setting):
        asked.append(setting)
        return HashEmbedder()

    answer = retrieve(served, "where are passwords hashed", configured_model="fake:hash", embedder_factory=factory)
    assert answer.mode == "hybrid" and asked == ["fake:hash"]
    assert {h.found for h in answer.hits} <= {"both", "lexical", "semantic"}
    assert any(h.found == "both" for h in answer.hits)
    assert not any(n.startswith("semantic search not available") for n in answer.notes)


def test_scores_are_rounded_and_repeatable(hybrid):
    served, _, _ = hybrid
    factory = lambda s: HashEmbedder()  # noqa: E731
    first = retrieve(served, "retry with backoff", embedder_factory=factory)
    second = retrieve(served, "retry with backoff", embedder_factory=factory)
    assert dumps(first) == dumps(second)
    assert all(h.score == round(h.score, 9) for h in first.hits)


def test_query_model_failure_falls_back_to_lexical(hybrid):
    served, _, _ = hybrid

    def broken(setting):
        raise ConnectionError("cannot connect")

    answer = retrieve(served, "password", embedder_factory=broken)
    assert answer.mode == "lexical" and answer.hits
    assert "semantic search not available: cannot connect" in answer.notes


# --- graph expansion (US2, T030) -------------------------------------------------------------------------------


def test_first_file_hits_list_their_neighbours_with_provenance(lexical):
    served, store, _ = lexical
    answer = retrieve(served, "password hashing")
    hit = next(h for h in answer.hits if h.path == "app/auth/passwords.py")
    assert hit.rank <= 5
    # written by hand from fixtures/repos/search-app: routes.py:3 and repository.py:3 import passwords.py
    assert [(n.path, n.line, n.confidence) for n in hit.incoming] == [
        ("app/auth/routes.py", 3, "resolved"),
        ("app/users/repository.py", 3, "resolved"),
    ]
    assert hit.outgoing == ()  # only stdlib imports: externals are left out
    claims = [n.claim for n in hit.incoming]
    assert [(c.kind, c.steps[0].path, c.steps[0].line) for c in claims] == [
        ("dependency", "app/auth/routes.py", 3), ("dependency", "app/users/repository.py", 3)
    ]
    assert [v.status for v in verify(claims, served.index, store)] == ["verified", "verified"]


def test_neighbour_that_is_also_a_hit_is_marked(lexical):
    served, _, _ = lexical
    answer = retrieve(served, "login password token")
    ranks = {h.path: h.rank for h in reversed(answer.hits)}
    marked = [n for h in answer.hits for n in (h.incoming or ()) + (h.outgoing or ()) if n.also_hit is not None]
    assert marked and all(ranks[n.path] == n.also_hit for n in marked)


def test_only_five_file_hits_are_expanded_and_documents_never(lexical):
    served, _, _ = lexical
    answer = retrieve(served, "password token payment retry email settings", limit=20)
    expanded = [h for h in answer.hits if h.incoming is not None]
    assert len(expanded) == 5
    assert all(h.incoming is None for h in answer.hits if h.kind == "section")
    assert all(len(h.incoming) <= 5 and len(h.outgoing) <= 5 for h in expanded)


def test_expand_off(lexical):
    answer = retrieve(lexical[0], "password", expand=False)
    assert all(h.incoming is None and h.outgoing is None for h in answer.hits)
    assert "imported by" not in render_text(answer)
