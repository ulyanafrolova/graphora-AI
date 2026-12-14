"""Search with a live embedding model (specs/023-semantic-search tasks T043). Skipped unless GRAPHORA_TEST_EMBED_MODEL
names a model, e.g. `ollama:embeddinggemma`. Asserts structure only: citations verify, relevant files are found."""

import os
import socket
from urllib.parse import urlsplit

import pytest

from conftest import REPO_ROOT
from graphora.agents.model import ollama_address
from graphora.search.embed import embedder_from_setting
from graphora.search.evaluate import evaluate_retrieval, load_questions
from graphora.search.retrieve import retrieve
from graphora.verify import verify
from search_helpers import served_fixture

SETTING = os.environ.get("GRAPHORA_TEST_EMBED_MODEL")
pytestmark = [pytest.mark.llm, pytest.mark.skipif(not SETTING, reason="set GRAPHORA_TEST_EMBED_MODEL to run")]


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    """Replaces the suite's network ban for this module (same name as the conftest fixture): only the model's
    address may be contacted (FR-016)."""
    parts = urlsplit(ollama_address())
    port = parts.port or 11434
    allowed = {(parts.hostname, port), ("localhost", port), ("127.0.0.1", port), ("::1", port)}
    real_connect, real_create = socket.socket.connect, socket.create_connection

    def check(address):
        if (address[0], address[1]) not in allowed:
            raise AssertionError(f"network access outside the model: {address}")

    def connect(self, address):
        if self.family in (socket.AF_INET, socket.AF_INET6):
            check(address)
        return real_connect(self, address)

    def create_connection(address, *args, **kwargs):
        check(address)
        return real_create(address, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket, "create_connection", create_connection)


@pytest.fixture(scope="module")
def live():
    return served_fixture(embedder=embedder_from_setting(SETTING))


def test_index_is_hybrid_and_citations_verify(live):
    served, store, _ = live
    assert store.header.semantic == "available", store.header.reason
    answer = retrieve(served, "how is a login token checked for expiry?", 20)
    assert answer.mode == "hybrid", answer.notes
    claims = [h.citation for h in answer.hits if h.citation is not None]
    assert claims and all(v.status == "verified" for v in verify(claims, served.index, store))


def test_name_less_questions_find_their_file(live):
    served, _, _ = live
    _, questions = load_questions(REPO_ROOT / "bench" / "search" / "questions.json")
    no_name = [q for q in questions if q.kind == "no_name"]
    hybrid = evaluate_retrieval(served, no_name)["hybrid"].overall.to_dict()
    assert hybrid["recall_at_10"] >= 0.75
