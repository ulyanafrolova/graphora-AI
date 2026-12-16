"""What a set of changed files can break (specs/024-change-impact)."""

import pytest

from graphora.graph.queries import MAX_CHANGED, change_impact, impact, index
from graphora.graph.results import dumps, render_text
from synthetic import edge, make_doc

# d → c → a, e → a, y → x, tests/test_c.py → c
EDGES = [edge("d.py", "c.py", 4), edge("c.py", "a.py", 2), edge("e.py", "a.py"), edge("y.py", "x.py"), edge("tests/test_c.py", "c.py", 3)]


def rows(answer):
    return [(i.node.removeprefix("file:"), i.distance, i.chain[-1].target.removeprefix("file:")) for i in answer.items]


def test_union_of_the_changed_files_nearest_first():
    answer = change_impact(index(make_doc(EDGES)), ["a.py", "x.py"])
    assert answer.changed == ("file:a.py", "file:x.py")
    assert rows(answer) == [("c.py", 1, "a.py"), ("e.py", 1, "a.py"), ("y.py", 1, "x.py"), ("d.py", 2, "a.py"), ("tests/test_c.py", 2, "a.py")]
    assert answer.total == 5 and answer.target is None and answer.question == "change_impact"


def test_one_changed_file_equals_impact():
    ix = index(make_doc(EDGES))
    assert [i.to_dict() for i in change_impact(ix, ["a.py"]).items] == [i.to_dict() for i in impact(ix, "a.py").items]


def test_a_changed_file_is_never_listed_as_affected():
    # c depends on a, and both changed: c is not "affected", and d is one step from the nearest changed file
    assert rows(change_impact(index(make_doc(EDGES)), ["a.py", "c.py"])) == [("d.py", 1, "c.py"), ("e.py", 1, "a.py"), ("tests/test_c.py", 1, "c.py")]


def test_paths_without_a_node_are_reported_not_failed():
    answer = change_impact(index(make_doc(EDGES)), ["README.md", "a.py", "../x"])
    assert answer.not_in_graph == (("../x", "invalid_path"), ("README.md", "not_in_snapshot"))
    assert answer.changed == ("file:a.py",)
    nothing = change_impact(index(make_doc(EDGES)), ["README.md"])
    assert (nothing.changed, nothing.items, nothing.total) == ((), (), 0)


def test_tests_to_run_are_changed_and_affected_test_files_whatever_the_limit():
    ix = index(make_doc(EDGES))
    assert change_impact(ix, ["a.py"], limit=1).tests == ("file:tests/test_c.py",)
    assert change_impact(ix, ["tests/test_c.py"]).tests == ("file:tests/test_c.py",)
    assert change_impact(ix, ["x.py"]).tests == ()


def test_depth_and_limit():
    ix = index(make_doc(EDGES))
    near = change_impact(ix, ["a.py"], max_depth=1)
    assert (rows(near), near.cut) == ([("c.py", 1, "a.py"), ("e.py", 1, "a.py")], True)
    assert change_impact(ix, ["a.py"], max_depth=2).cut is False
    cut = change_impact(ix, ["a.py"], limit=2)
    assert (len(cut.items), cut.total, cut.truncated) == (2, 4, True)


def test_heuristic_links_stay_marked():
    ix = index(make_doc([edge("b.py", "a.py", confidence="heuristic", reason="nearest_root"), edge("c.py", "b.py")]))
    assert [(i.node, i.confidence) for i in change_impact(ix, ["a.py"]).items] == [("file:b.py", "heuristic"), ("file:c.py", "heuristic")]


def test_type_only_links_can_be_left_out():
    ix = index(make_doc([edge("b.ts", "a.ts", type_only=True), edge("c.ts", "a.ts")]))
    assert [i.node for i in change_impact(ix, ["a.ts"], include_type_only=False).items] == ["file:c.ts"]


def test_duplicates_and_order_do_not_matter():
    ix = index(make_doc(EDGES))
    assert dumps(change_impact(ix, ["x.py", "a.py", "a.py", "./a.py"])) != b""
    assert dumps(change_impact(ix, ["x.py", "a.py", "a.py"])) == dumps(change_impact(ix, ["a.py", "x.py"]))


@pytest.mark.parametrize("targets", [[], [""]])
def test_needs_a_path(targets):
    with pytest.raises(ValueError, match="at least one changed path"):
        change_impact(index(make_doc(EDGES)), targets)


def test_too_many_paths():
    with pytest.raises(ValueError, match=f"at most {MAX_CHANGED}"):
        change_impact(index(make_doc(EDGES)), [f"f{n}.py" for n in range(MAX_CHANGED + 1)])


def test_text_and_json():
    answer = change_impact(index(make_doc(EDGES)), ["a.py", "gone.py"])
    text = render_text(answer)
    assert "changed: a.py\n" in text and "not in the graph: gone.py (not_in_snapshot)\n" in text
    assert "d.py  [2]  d.py:4 → c.py:2 → a.py\n" in text and "test to run: tests/test_c.py\n" in text
    body = answer.to_dict()
    assert body["changed"] == ["file:a.py"] and body["tests"] == ["file:tests/test_c.py"]
    assert body["not_in_graph"] == [{"path": "gone.py", "status": "not_in_snapshot"}]
    assert body["options"]["targets"] == ["a.py", "gone.py"]


def test_exactly_the_maximum_number_of_paths_is_accepted():
    answer = change_impact(index(make_doc(EDGES)), ["a.py", *[f"f{n}.py" for n in range(MAX_CHANGED - 1)]])
    assert answer.changed == ("file:a.py",) and len(answer.not_in_graph) == MAX_CHANGED - 1


def test_files_in_a_cycle_are_each_reported_once():
    # p ⇄ q, r → p: changing p affects q and r; p itself is never listed although q leads back to it
    ix = index(make_doc([edge("p.py", "q.py"), edge("q.py", "p.py"), edge("r.py", "p.py")]))
    assert rows(change_impact(ix, ["p.py"])) == [("q.py", 1, "p.py"), ("r.py", 1, "p.py")]
    assert rows(change_impact(ix, ["p.py", "q.py"])) == [("r.py", 1, "p.py")]


def test_the_same_answer_twice():
    ix = index(make_doc(EDGES))
    assert dumps(change_impact(ix, ["x.py", "a.py"])) == dumps(change_impact(ix, ["x.py", "a.py"]))
    assert "tests/test_c.py" in render_text(change_impact(ix, ["a.py"]))
