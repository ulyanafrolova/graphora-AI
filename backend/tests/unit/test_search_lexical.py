"""BM25 over piece terms (specs/023-semantic-search research R4), checked against scores written out by hand."""

import math

import pytest

from graphora.search.lexical import Bm25

DOCS = [{"hash": 2, "password": 1}, {"hash": 1}, {"email": 4}]
KEYS = [("b.py", 1), ("a.py", 1), ("c.py", 1)]


def _score(tf, dl, df, n=3, avgdl=8 / 3, k1=1.2, b=0.75):
    idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
    return idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * dl / avgdl))


def test_scores_match_the_formula():
    ranked = Bm25(DOCS, KEYS).rank(["hash"], top=10)
    # the short piece wins: 2.2 / 1.6375 ≈ 1.343 against 4.4 / 3.3125 ≈ 1.328 (times the same idf)
    assert [i for i, _ in ranked] == [1, 0]
    assert ranked[0][1] == pytest.approx(_score(tf=1, dl=1, df=2))
    assert ranked[1][1] == pytest.approx(_score(tf=2, dl=3, df=2))


def test_two_terms_add_up():
    ranked = Bm25(DOCS, KEYS).rank(["hash", "password"], top=10)
    assert ranked[0][0] == 0
    assert ranked[0][1] == pytest.approx(_score(2, 3, 2) + _score(1, 3, 1))


def test_equal_scores_follow_path_then_line():
    docs = [{"x": 1}, {"x": 1}, {"x": 1}]
    keys = [("b.py", 1), ("a.py", 9), ("a.py", 2)]
    assert [i for i, _ in Bm25(docs, keys).rank(["x"], top=10)] == [2, 1, 0]


def test_unknown_terms_match_nothing_and_top_cuts():
    bm = Bm25(DOCS, KEYS)
    assert bm.rank(["missing"], top=10) == []
    assert len(bm.rank(["hash"], top=1)) == 1
    assert bm.known("hash") and not bm.known("missing")
