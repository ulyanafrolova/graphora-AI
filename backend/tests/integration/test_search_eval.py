"""The lexical evaluation on search-app keeps its recorded floor (specs/023-semantic-search tasks T042), and
`graphora eval-search` runs on a stored snapshot."""

import json

import pytest

from conftest import REPO_ROOT, analyze_fixture
from graphora.search.evaluate import evaluate_retrieval, load_questions
from search_helpers import HashEmbedder, served_fixture
from test_search_surfaces import run_cli

QUESTIONS = REPO_ROOT / "bench" / "search" / "questions.json"
# Floors from the first honest run, rounded down to 0.05 (docs/evaluation/search.md). A drop is a regression.
LEXICAL_RECALL_AT_10 = 0.75
LEXICAL_MRR = 0.55


def test_lexical_floor():
    _, questions = load_questions(QUESTIONS)
    served, _, _ = served_fixture()
    lexical = evaluate_retrieval(served, questions)["lexical"].overall.to_dict()
    assert lexical["recall_at_10"] >= LEXICAL_RECALL_AT_10
    assert lexical["mrr"] >= LEXICAL_MRR


def test_every_mode_runs_with_a_semantic_index():
    _, questions = load_questions(QUESTIONS)
    served, _, _ = served_fixture(embedder=HashEmbedder())
    results = evaluate_retrieval(served, questions, embedder_factory=lambda s: HashEmbedder())
    assert all(r.available and r.overall.questions == 24 for r in results.values())


@pytest.mark.db
def test_cli(store, database_url, monkeypatch):
    monkeypatch.delenv("GRAPHORA_EMBED_MODEL", raising=False)
    analysis = analyze_fixture("search-app")
    store.put("search-app", analysis)
    snap = analysis.doc.snapshot
    common = ("--repository", "search-app", "--snapshot", snap, "--database", database_url)
    assert run_cli("index", *common)[0] == 0
    code, out, _ = run_cli("eval-search", "--questions", str(QUESTIONS), *common)
    assert code == 0 and "lexical" in out.decode() and "recall@10" in out.decode()
    code, out, _ = run_cli("eval-search", "--questions", str(QUESTIONS), *common, "--format", "json")
    data = json.loads(out)
    assert data["retrieval"]["lexical"]["overall"]["questions"] == 24
    assert data["retrieval"]["semantic"]["available"] is False
    assert run_cli("eval-search", "--questions", "/nonexistent.json", *common)[0] == 2
