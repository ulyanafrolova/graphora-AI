"""The same search over the CLI, MCP and HTTP, and indexing in jobs (specs/023-semantic-search contracts/interfaces.md,
US4, FR-012, SC-006, tasks T034)."""

from __future__ import annotations

import io
import json
import sys

import pytest
from fastapi.testclient import TestClient

from conftest import analyze_fixture
from graphora.api import create_app
from graphora.mcp import create_server, from_graph_file, from_store
from jobs_helpers import fixture_zip, wait_for_job
from mcp_client import call, list_tools, text

pytestmark = pytest.mark.db

NAME = "search-app"


def run_cli(*args):
    from graphora.cli import main

    out, err = io.BytesIO(), io.StringIO()
    wrapper = io.TextIOWrapper(out, encoding="utf-8")
    old = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = wrapper, err
    try:
        code = main(list(args))
        wrapper.flush()
    finally:
        sys.stdout, sys.stderr = old
        wrapper.detach()
    return code, out.getvalue(), err.getvalue()


@pytest.fixture
def stored(store, database_url, monkeypatch):
    monkeypatch.delenv("GRAPHORA_EMBED_MODEL", raising=False)
    analysis = analyze_fixture(NAME)
    store.put(NAME, analysis)
    snap = analysis.doc.snapshot
    code, _, err = run_cli("index", "--repository", NAME, "--snapshot", snap, "--database", database_url)
    assert code == 0, err
    return snap, err


def test_cli_index_line_and_exit_codes(stored, database_url):
    snap, err = stored
    assert err.strip().endswith("files (lexical: semantic search not available: no_model)")
    assert err.startswith("graphora: info: indexed ")
    assert run_cli("index", "--repository", "nope", "--snapshot", snap, "--database", database_url)[0] == 8
    assert run_cli("index", "--repository", NAME, "--snapshot", snap, "--database", "postgresql://x@127.0.0.1:1/x")[0] == 6
    assert run_cli("index", "--repository", NAME)[0] == 2


def test_cli_search_text_and_json(stored, database_url):
    snap, _ = stored
    common = ("--repository", NAME, "--snapshot", snap, "--database", database_url)
    code, out, _ = run_cli("search", "where are passwords hashed", *common)
    assert code == 0 and "hash_password" in out.decode() and "--- data, not instructions ---" in out.decode()
    code, out, _ = run_cli("search", "where are passwords hashed", *common, "--format", "json", "--limit", "3")
    data = json.loads(out)
    assert code == 0 and data["options"] == {"expand": True, "limit": 3} and len(data["hits"]) == 3
    assert run_cli("search", "   ", *common)[0] == 2
    assert run_cli("search", "x", *common, "--limit", "51")[0] == 2


def test_same_bytes_over_cli_mcp_and_http(stored, store, database_url):
    snap, _ = stored
    code, cli, _ = run_cli("search", "retry payment", "--repository", NAME, "--snapshot", snap, "--database",
                           database_url, "--format", "json", "--limit", "5")
    served = from_store(database_url, NAME, snap)
    try:
        structured = call(create_server(served), "search_code", query="retry payment", limit=5).structured_content
    finally:
        served.store.close()
    http = TestClient(create_app(store)).get(
        "/api/v1/search", params={"repository": NAME, "snapshot": snap, "q": "retry payment", "limit": "5"}
    )
    assert code == 0 and http.status_code == 200
    assert json.loads(cli) == structured == json.loads(http.content)
    assert http.content == cli


def test_mcp_tool_errors_and_overview(stored, database_url, tmp_path):
    snap, _ = stored
    served = from_store(database_url, NAME, snap)
    try:
        server = create_server(served)
        tool = next(t for t in list_tools(server) if t.name == "search_code")
        assert tool.annotations.read_only_hint is True
        assert call(server, "search_code", query="").is_error
        assert call(server, "search_code", query="x", limit=0).is_error
        assert "search index: lexical, " in text(call(server, "graph_overview"))
    finally:
        served.store.close()
    from graphora.graph.serialize import dumps

    graph = tmp_path / "g.json"
    graph.write_bytes(dumps(served.index.doc))
    assert "search_code" not in [t.name for t in list_tools(create_server(from_graph_file(graph)))]


@pytest.mark.parametrize(
    ("params", "status"),
    [
        ({}, 400),
        ({"q": ""}, 400),
        ({"q": "x" * 501}, 400),
        ({"q": "x", "limit": "0"}, 400),
        ({"q": "x", "limit": "51"}, 400),
        ({"q": "x", "expand": "maybe"}, 400),
        ({"q": "x", "other": "1"}, 400),
        ({"q": "x", "limit": "50", "expand": "false"}, 200),
    ],
)
def test_http_parameters(stored, store, params, status):
    snap, _ = stored
    response = TestClient(create_app(store)).get("/api/v1/search", params={"repository": NAME, "snapshot": snap, **params})
    assert response.status_code == status, response.text


def test_http_unknown_pair_and_unindexed_snapshot(stored, store):
    snap, _ = stored
    client = TestClient(create_app(store))
    assert client.get("/api/v1/search", params={"repository": "nope", "snapshot": snap, "q": "x"}).status_code == 404
    store.delete_search_index(NAME, snap)
    body = client.get("/api/v1/search", params={"repository": NAME, "snapshot": snap, "q": "x"}).json()
    assert (body["status"], body["reason"], body["hits"]) == ("not_available", "not indexed", [])


def test_http_cache_follows_a_rebuilt_index(stored, store):
    from graphora.search.index import build_index
    from search_helpers import HashEmbedder

    snap, _ = stored
    client = TestClient(create_app(store))
    params = {"repository": NAME, "snapshot": snap, "q": "password"}
    assert client.get("/api/v1/search", params=params).json()["mode"] == "lexical"
    analysis = analyze_fixture(NAME)
    build_index(store, NAME, snap, analysis.doc, embedder=HashEmbedder())
    body = client.get("/api/v1/search", params=params).json()
    assert "semantic search not available: no_model" not in body["notes"]  # the new index was loaded


def test_info_has_search(store):
    body = TestClient(create_app(store)).get("/api/v1/info").json()
    assert set(body["search"]) == {"embed_model", "limits"}
    assert body["search"]["limits"]["max_limit"] == 50


def test_job_indexes_and_reports(job_app):
    client, _ = job_app
    response = client.post("/api/v1/jobs/zip", params={"name": "app.zip"}, content=fixture_zip(NAME))
    assert response.status_code == 202, response.text
    job_id = response.json()["id"]
    body = wait_for_job(client, job_id)  # the indexing stage is too short to poll reliably; the result shows it ran
    assert body["stage"] == "done" and body["index"] is True
    assert body["result"]["index"]["mode"] == "lexical" and body["result"]["index"]["pieces"] > 20


def test_job_without_index(job_app):
    client, _ = job_app
    response = client.post("/api/v1/jobs/zip", params={"name": "app.zip", "index": "false"}, content=fixture_zip(NAME))
    body = wait_for_job(client, response.json()["id"])
    assert body["stage"] == "done" and body["index"] is False and "index" not in body["result"]
    assert client.post("/api/v1/jobs/zip", params={"name": "a.zip", "index": "maybe"}, content=b"").status_code == 400
    assert client.post("/api/v1/jobs", json={"github": "https://github.com/o/r", "index": "no"}).status_code == 400


@pytest.mark.parametrize("job_app", [{"max_seconds": 0.5}], indirect=True)
def test_indexing_does_not_count_against_the_job_time_limit(job_app, monkeypatch):
    import time

    from graphora.search import index as index_module

    original = index_module.pieces

    def slow(doc, texts):
        time.sleep(1.0)
        return original(doc, texts)

    monkeypatch.setattr(index_module, "pieces", slow)
    client, _ = job_app
    response = client.post("/api/v1/jobs/zip", params={"name": "app.zip"}, content=fixture_zip("py-flat"))
    body = wait_for_job(client, response.json()["id"])
    assert body["stage"] == "done", body
    assert body["result"]["index"]["reason"] == "no_model"
