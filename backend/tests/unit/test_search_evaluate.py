"""Evaluation metrics on hand-made rankings (specs/023-semantic-search tasks T039)."""

import json

import pytest

from conftest import REPO_ROOT
from graphora.search.evaluate import Metrics, Place, first_rank, load_questions, matches


def test_matching_by_path_or_by_name():
    assert matches(Place("a.py"), Place("a.py", "f"))
    assert matches(Place("a.py", "f"), Place("a.py", "f"))
    assert not matches(Place("a.py", "f"), Place("a.py", "g"))
    assert not matches(Place("a.py"), Place("b.py"))


def test_metrics_by_hand():
    # q1: relevant at rank 2; q2: at rank 7; q3: never
    rankings = {
        "q1": ([Place("a.py", "f")], [[Place("x.py")], [Place("a.py", "f")], [Place("y.py")]]),
        "q2": ([Place("b.py")], [[Place(f"z{i}.py")] for i in range(6)] + [[Place("b.py", "g")]]),
        "q3": ([Place("c.py")], [[Place("x.py")]]),
    }
    m = Metrics()
    ranks = {q: first_rank(rel, ranked) for q, (rel, ranked) in rankings.items()}
    assert ranks == {"q1": 2, "q2": 7, "q3": None}
    for rank in ranks.values():
        m.add(rank)
    assert m.to_dict() == {"questions": 3, "recall_at_5": round(1 / 3, 4), "recall_at_10": round(2 / 3, 4),
                           "mrr": round((1 / 2 + 1 / 7) / 3, 4)}


def test_neighbours_count_when_listed_with_the_hit():
    ranked = [[Place("x.py"), Place("b.py")]]
    assert first_rank([Place("b.py")], ranked) == 1


def test_question_file_loads(tmp_path):
    corpus, questions = load_questions(REPO_ROOT / "bench" / "search" / "questions.json")
    assert corpus == "search-app" and len(questions) == 24
    assert {q.kind for q in questions} == {"no_name", "named", "other_language", "document", "injection"}
    assert all(q.injected for q in questions if q.kind == "injection")
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"corpus": "x", "questions": [{"id": "1", "kind": "odd", "question": "?", "relevant": [{"path": "a"}]}]}))
    with pytest.raises(ValueError):
        load_questions(bad)


def test_relevant_places_exist_in_the_corpus():
    expected = json.loads((REPO_ROOT / "fixtures/repos/search-app/expected.json").read_text(encoding="utf-8"))
    files = {c["path"] for c in expected["coverage"]}
    names = {(n["id"].removeprefix("file:"), d["name"]) for n in expected["nodes"] for d in n.get("definitions") or ()}
    _, questions = load_questions(REPO_ROOT / "bench" / "search" / "questions.json")
    for q in questions:
        for r in q.relevant:
            assert r.path in files, (q.id, r)
            if r.name and not r.path.endswith(".md"):
                assert (r.path, r.name) in names, (q.id, r)
