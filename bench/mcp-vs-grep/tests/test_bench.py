"""The benchmark's own code: answer parsing, scoring, and the independent import reader.
Run from backend/: uv run pytest ../bench/mcp-vs-grep/tests -q"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import score  # noqa: E402


def row(answer):
    return {"group": "grep", "id": "q", "trial": 1, "seconds": 1.0, "tokens_in": 0, "tokens_out": 0, "model_calls": 1, "error": None, "tool_calls": [], "answer": answer}


def test_a_missing_answer_line_is_never_credited():
    assert score.parse("I think it is a.py", "files") is None
    for expected in (["a.py"], []):
        got = score.score(row("I think it is a.py"), {"kind": "dependents", "answer": "files", "expected": expected}, {"a.py"})
        assert got["f1"] == 0.0 and got["correct"] is False and got["no_answer"] is True


def test_wrong_and_invented_files_are_counted_apart():
    question = {"kind": "dependents", "answer": "files", "expected": ["a.py", "b.py"]}
    got = score.score(row('ANSWER: ["a.py", "./c.py", "ghost.py"]'), question, {"a.py", "b.py", "c.py"})
    assert (got["named"], got["wrong"], got["invented"], got["unsupported"]) == (3, 1, 1, 2)
    assert got["precision"] == 0.333 and got["recall"] == 0.5 and got["correct"] is False
    assert score.score(row('ANSWER: ["b.py", "file:a.py"]'), question, {"a.py", "b.py"})["correct"] is True


def test_yes_and_no_are_read_from_the_first_word():
    assert score.parse("ANSWER: yes, because a imports b", "yesno") == "yes"
    assert score.parse("thinking…\nANSWER: No.", "yesno") == "no"
    assert score.parse("ANSWER: maybe", "yesno") is None
