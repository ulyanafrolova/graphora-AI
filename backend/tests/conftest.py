from __future__ import annotations

import io
import json
import socket
import sys
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURES = REPO_ROOT / "fixtures" / "repos"
SCHEMA_PATH = REPO_ROOT / "schema" / "graph.schema.json"


def _deny_network(*args: object, **kwargs: object) -> None:
    raise AssertionError("network access in tests")


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """The suite runs offline (002 research § R10)."""
    monkeypatch.setattr(socket.socket, "connect", _deny_network)
    monkeypatch.setattr(socket.socket, "connect_ex", _deny_network)
    monkeypatch.setattr(socket, "create_connection", _deny_network)


def run_analyze(directory: Path | str, *args: str) -> tuple[int, bytes, str]:
    """Run `graphora analyze` in-process and capture stdout bytes and stderr text."""
    from graphora.cli import main

    out_buf, err_buf = io.BytesIO(), io.StringIO()
    out = io.TextIOWrapper(out_buf, encoding="utf-8", newline="")
    old_out, old_err = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = out, err_buf
    try:
        code = main(["analyze", str(directory), *args])
    finally:
        out.flush()
        sys.stdout, sys.stderr = old_out, old_err
    return code, out_buf.getvalue(), err_buf.getvalue()


def run_query(*args: str) -> tuple[int, bytes, str]:
    """Run `graphora query` in-process and capture stdout bytes and stderr text."""
    from graphora.cli import main

    out_buf, err_buf = io.BytesIO(), io.StringIO()
    out = io.TextIOWrapper(out_buf, encoding="utf-8", newline="")
    old_out, old_err = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = out, err_buf
    try:
        code = main(["query", *args])
    finally:
        out.flush()
        sys.stdout, sys.stderr = old_out, old_err
    return code, out_buf.getvalue(), err_buf.getvalue()


_ANALYZED: dict[str, bytes] = {}


def analyzed_graph(name: str) -> bytes:
    """The graph document `graphora analyze` writes for a fixture, cached for the session (004 tasks T002)."""
    if name not in _ANALYZED:
        code, out, err = run_analyze(FIXTURES / name / "repo")
        assert code == 0, err
        _ANALYZED[name] = out
    return _ANALYZED[name]


def _snapshot_kind(snapshot: str) -> str:
    if snapshot.startswith("content:"):
        return "content"
    return "dirty" if "+dirty:" in snapshot else "sha"


def edge_key(e: dict[str, Any]) -> tuple[str, int, str, str, str, str]:
    return (e["source"], e["line"], e["target"], e["symbol"] or "", e.get("alias") or "", e["type"])


def project(doc: dict[str, Any], sections: set[str]) -> dict[str, Any]:
    """Reduce a graph document to the hand-checkable shape used by expected.json (001 research § R10, 003 § R9)."""
    out: dict[str, Any] = {}
    if "nodes" in sections:
        nodes = []
        for n in doc["nodes"]:
            item = {"id": n["id"], "kind": n["kind"]}
            if n["kind"] == "external":
                item["category"] = n["category"]
            if n["kind"] in ("external", "unresolved"):
                item["ecosystem"] = n["ecosystem"]
            if n["kind"] == "asset":
                item["path"] = n["path"]
            if n["kind"] == "file":
                item["language"] = n["language"]
                item["definitions"] = n["definitions"]
                if "exports" in n:
                    item["exports"] = n["exports"]
                if "project" in n:
                    item["project"] = n["project"]
            if n["kind"] in ("project", "solution"):
                item["path"] = n["path"]
            nodes.append(item)
        out["nodes"] = sorted(nodes, key=lambda n: n["id"])
    if "edges" in sections:
        edges = []
        for e in doc["edges"]:
            item = {
                "source": e["source"],
                "target": e["target"],
                "type": e["type"],
                "form": e["form"],
                "symbol": e["symbol"],
                "line": e["line"],
                "confidence": e["confidence"],
                "reason": e.get("reason"),
            }
            if e["type_only"]:
                item["type_only"] = True
            if "alias" in e:
                item["alias"] = e["alias"]
            if "route_line" in e:
                item["route_line"] = e["route_line"]
            if "directive" in e:
                item["directive"] = e["directive"]
                item["global_using"] = e["global_using"]
            edges.append(item)
        out["edges"] = sorted(edges, key=edge_key)
    if "coverage" in sections:
        out["coverage"] = doc["coverage"]["files"]
    if "skipped" in sections:
        out["skipped"] = doc["coverage"]["skipped"]
    if "snapshot_kind" in sections:
        out["snapshot_kind"] = _snapshot_kind(doc["snapshot"])
    if "history" in sections:
        out["history"] = doc["history"]
    return out


@pytest.fixture(scope="session")
def validator():
    from jsonschema import Draft202012Validator

    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


# --- 005 analysis store (specs/005-storage-http-api/research.md § R12) -------------------------------------

DEFAULT_LIMITS = (5000, 50 * 1024 * 1024)


@pytest.fixture(scope="session")
def database_url() -> str:
    import os

    url = os.environ.get("GRAPHORA_TEST_DATABASE_URL")
    if not url:
        pytest.fail(
            "GRAPHORA_TEST_DATABASE_URL is not set: run `make db` and export "
            "GRAPHORA_TEST_DATABASE_URL=postgresql://graphora:graphora@127.0.0.1:5432/graphora_test, "
            "or deselect store tests with -m 'not db'",
            pytrace=False,
        )
    return url


@pytest.fixture
def store(database_url):
    """An empty store. psycopg's libpq connects outside Python's `socket`, so `_no_network` stays on."""
    from graphora.store import Store

    s = Store.open(database_url)
    s._conn.execute("TRUNCATE search_pieces, search_indexes, files, analyses, blobs")
    yield s
    s.close()


def analyze_fixture(name: str):
    return analyze_dir(FIXTURES / name / "repo")


def analyze_dir(root: Path):
    """As `graphora analyze` without `--store`: the analysis plus the folder's history (014)."""
    import dataclasses

    from graphora.graph.build import analyze
    from graphora.history import collect_history
    from graphora.ingest.walk import Deadline

    result = analyze(root, *DEFAULT_LIMITS, Deadline(300))
    history = collect_history(root, result.doc, deadline=Deadline(300))
    return dataclasses.replace(result, doc=dataclasses.replace(result.doc, history=history))


# --- 010 end-to-end pipeline (specs/010-end-to-end-pipeline tasks T002) ------------------------------------


@pytest.fixture
def fake_gh(monkeypatch):
    """A FakeGitHub installed as `graphora.ingest.github._open`; the test registers the URLs it serves."""
    from fake_github import FakeGitHub
    from graphora.ingest import github

    fake = FakeGitHub()
    monkeypatch.setattr(github, "_open", fake)
    return fake


@pytest.fixture
def job_app(request, store, database_url, tmp_path):
    """(TestClient, JobRunner) over the test store. Override runner arguments with indirect parametrization:
    `@pytest.mark.parametrize("job_app", [{"workers": 2}], indirect=True)`; limit keys go to `PipelineLimits`."""
    from fastapi.testclient import TestClient

    from graphora.api import create_app
    from graphora.pipeline import LIMIT_KEYS, PipelineLimits
    from graphora.pipeline.jobs import JobRunner

    options = dict(getattr(request, "param", {}))
    limits = PipelineLimits(**{k: options.pop(k) for k in LIMIT_KEYS if k in options})
    options.setdefault("database_url", database_url)
    runner = JobRunner(options.pop("database_url"), limits, work_dir=tmp_path / "jobs", **options)
    runner.start()
    try:
        yield TestClient(create_app(store, runner)), runner
    finally:
        runner.stop()


# --- 013 ask over HTTP (specs/013-ask-sse tasks T007) ------------------------------------------------------------


class AskWorld:
    """The test app with an ask service over the stored `py-cycles` fixture; `models` are handed out in order."""

    def __init__(self, client, service, snapshot, store):
        self.client, self.service, self.snapshot, self.store = client, service, snapshot, store
        self.models: list = []
        self.built = 0

    def factory(self, setting):
        self.built += 1
        return self.models.pop(0)

    def body(self, question="What breaks if I change loop/a.py?", **more):
        return {"repository": "py-cycles", "snapshot": self.snapshot, "question": question} | more


@pytest.fixture
def ask_app(request, store, database_url):
    from fastapi.testclient import TestClient

    from graphora.api import create_app
    from graphora.api.ask import AskService

    options = dict(getattr(request, "param", {}))
    analysis = analyze_fixture("py-cycles")
    store.put("py-cycles", analysis)
    world = AskWorld(None, None, analysis.doc.snapshot, store)
    service = AskService(store, database_url, "scripted:test", limit=options.get("limit", 1), model_factory=world.factory)
    runner = options.get("runner")
    world.service = service
    world.client = TestClient(create_app(store, runner, service))
    try:
        yield world
    finally:
        service.stop(timeout=10)
