"""Graph question routes: defaults, targets and errors (specs/018-http-queries contracts/http-api.md)."""

import pytest
from fastapi.testclient import TestClient

from conftest import analyze_fixture, run_query
from graphora.api import create_app

pytestmark = pytest.mark.db

_ANALYSES = {}


@pytest.fixture
def client(store):
    return TestClient(create_app(store))


@pytest.fixture
def put(store, tmp_path):
    """Store a fixture; returns its snapshot and the stored graph as a file for the CLI."""

    def put(name):
        if name not in _ANALYSES:
            _ANALYSES[name] = analyze_fixture(name)
        snapshot = _ANALYSES[name].doc.snapshot
        store.put(name, _ANALYSES[name])
        graph = tmp_path / f"{name}.json"
        graph.write_bytes(store.get_analysis(name, snapshot).graph)
        return snapshot, str(graph)

    return put


def get(client, question, repo, snapshot, **params):
    return client.get(f"/api/v1/{question}", params={"repository": repo, "snapshot": snapshot} | params)


def cli(graph, *args):
    code, out, err = run_query(graph, *args, "--format", "json")
    assert (code, err) == (0, "")
    return out


def error(response, status, kind):
    assert response.status_code == status, response.text
    assert response.json()["error"]["kind"] == kind
    return response.json()["error"]["message"]


def test_default_limit(client, put):
    snapshot, graph = put("ts-app")
    response = get(client, "dependents", "ts-app", snapshot, target="src/util.ts")
    assert response.json()["options"]["limit"] == 50
    assert response.content == cli(graph, "dependents", "src/util.ts", "--limit", "50")


def test_limit_cuts(client, put):
    snapshot, _ = put("ts-app")
    none = get(client, "dependents", "ts-app", snapshot, target="src/util.ts", limit="0").json()
    assert (none["items"], none["total"], none["truncated"]) == ([], 2, True)
    one = get(client, "dependents", "ts-app", snapshot, target="src/util.ts", limit="1").json()
    assert (len(one["items"]), one["total"], one["truncated"]) == (1, 2, True)


@pytest.mark.parametrize("target", ["./src/util.ts", "src/util.ts/", "file:src/util.ts"])
def test_target_spellings(client, put, target):
    snapshot, _ = put("ts-app")
    same = get(client, "dependents", "ts-app", snapshot, target="src/util.ts")
    assert same.status_code == 200
    assert get(client, "dependents", "ts-app", snapshot, target=target).content == same.content


def test_target_not_found(client, put):
    snapshot, _ = put("ts-app")
    assert "is not in snapshot" in error(get(client, "impact", "ts-app", snapshot, target="nope.ts"), 404, "not_found")
    message = error(get(client, "neighbors", "ts-app", snapshot, target="node_modules/x.js"), 404, "not_found")
    assert "excluded_dir" in message


@pytest.mark.parametrize("target", ["../x", "/etc/passwd", "a\\b"])
def test_invalid_path(client, put, target):
    snapshot, _ = put("ts-app")
    error(get(client, "dependencies", "ts-app", snapshot, target=target), 400, "bad_request")


def test_options_equal_the_cli(client, put):
    snapshot, graph = put("ts-app")
    response = get(client, "dependents", "ts-app", snapshot, target="src/util.ts", symbol="helper")
    assert response.content == cli(graph, "dependents", "src/util.ts", "--symbol", "helper", "--limit", "50")
    response = get(client, "impact", "ts-app", snapshot, target="src/util.ts", max_depth="1", follow_barrels="true")
    assert response.content == cli(graph, "impact", "src/util.ts", "--max-depth", "1", "--follow-barrels", "--limit", "50")


def test_project_level(client, put):
    snapshot, graph = put("csharp-multiproject")
    response = get(client, "impact", "csharp-multiproject", snapshot, target="src/Core/Core.csproj", level="project")
    assert response.status_code == 200
    assert response.content == cli(graph, "impact", "src/Core/Core.csproj", "--level", "project", "--limit", "50")


def test_key_files_default_limit(client, put):
    snapshot, graph = put("ts-app")
    response = get(client, "key_files", "ts-app", snapshot)
    assert response.json()["options"]["limit"] == 10
    assert response.content == cli(graph, "key-files")


def test_projects_without_csharp(client, put):
    snapshot, graph = put("ts-app")
    response = get(client, "projects", "ts-app", snapshot)
    assert response.status_code == 200
    assert response.content == cli(graph, "projects")


@pytest.mark.parametrize("question", ["overview", "projects"])
@pytest.mark.parametrize("param", [{"limit": "1"}, {"include_type_only": "true"}])
def test_no_options(client, put, question, param):
    snapshot, _ = put("ts-app")
    error(get(client, question, "ts-app", snapshot, **param), 400, "bad_request")


def test_cycles_without_type_only(client, put):
    snapshot, graph = put("py-cycles")
    response = get(client, "cycles", "py-cycles", snapshot, include_type_only="false")
    assert response.content == cli(graph, "cycles", "--no-type-only", "--limit", "50")


def test_unknown_name(client, put):
    snapshot, graph = put("ts-app")
    response = get(client, "definitions", "ts-app", snapshot, name="NoSuchName")
    assert response.status_code == 200
    assert response.json()["total"] == 0
    assert response.content == cli(graph, "definitions", "NoSuchName", "--limit", "50")


@pytest.mark.parametrize(
    ("params", "message"),
    [
        ({}, "missing parameter: name"),
        ({"name": ""}, "missing parameter: name"),
        ({"name": "x", "target": "x"}, "unknown parameter: target"),
        ({"name": "x", "include_type_only": "true"}, "unknown parameter: include_type_only"),
    ],
)
def test_definitions_parameters(client, put, params, message):
    snapshot, _ = put("ts-app")
    assert error(get(client, "definitions", "ts-app", snapshot, **params), 400, "bad_request") == message


ERRORS = [
    ("impact", {"target": "src/util.ts", "other": "1"}, 400, "bad_request"),
    ("impact", {}, 400, "bad_request"),
    ("impact", {"target": ""}, 400, "bad_request"),
    ("cycles", {"include_type_only": "yes"}, 400, "bad_request"),
    ("cycles", {"limit": "x"}, 400, "bad_request"),
    ("cycles", {"limit": "501"}, 400, "bad_request"),
    ("cycles", {"limit": "-1"}, 400, "bad_request"),
    ("cycles", {"level": "module"}, 400, "bad_request"),
    ("impact", {"target": "src/util.ts", "max_depth": "0"}, 400, "bad_request"),
    ("cycles", {"symbol": "x"}, 400, "bad_request"),
    ("dependents", {"target": "src/util.ts", "max_depth": "1"}, 400, "bad_request"),
    ("dependents", {"target": "src/util.ts", "symbol": ""}, 400, "bad_request"),
    ("dependents", {"target": "src/util.ts", "level": "project", "symbol": "helper"}, 400, "bad_request"),
    ("impact", {"target": "src/util.ts", "level": "project", "follow_barrels": "true"}, 400, "bad_request"),
    ("cycles", {"level": "project", "include_type_only": "false"}, 400, "bad_request"),
    ("neighbors", {"target": "src/util.ts", "level": "file"}, 400, "bad_request"),
]


@pytest.mark.parametrize(("question", "params", "status", "kind"), ERRORS)
def test_errors(client, put, question, params, status, kind):
    snapshot, _ = put("ts-app")
    response = get(client, question, "ts-app", snapshot, **params)
    assert set(response.json()) == {"error"} and set(response.json()["error"]) == {"kind", "message"}
    error(response, status, kind)


def test_repeated_parameter(client, put):
    snapshot, _ = put("ts-app")
    response = client.get(f"/api/v1/cycles?repository=ts-app&snapshot={snapshot}&limit=1&limit=2")
    assert error(response, 400, "bad_request") == "parameter given more than once: limit"


def test_missing_repository_or_snapshot(client, put):
    snapshot, _ = put("ts-app")
    assert error(get(client, "overview", "nope", snapshot), 404, "not_found") == "repository not found: nope"
    message = error(get(client, "overview", "ts-app", "content:0000000000000000"), 404, "not_found")
    assert message.startswith("snapshot not found")
    error(client.get("/api/v1/cycles", params={"snapshot": snapshot}), 400, "bad_request")


ROUTES = {
    "dependencies": {"target": "src/util.ts"},
    "dependents": {"target": "src/util.ts"},
    "impact": {"target": "src/util.ts"},
    "neighbors": {"target": "src/util.ts"},
    "cycles": {},
    "key_files": {},
    "definitions": {"name": "helper"},
    "overview": {},
    "projects": {},
    "components": {},
}


def test_stale(store, client, put):
    snapshot, _ = put("ts-app")
    store._conn.execute("UPDATE analyses SET schema_version = schema_version - 1")
    for question, params in ROUTES.items():
        message = error(get(client, question, "ts-app", snapshot, **params), 409, "stale")
        assert message.endswith("analyze it again")


HOSTILE = "<script>alert(1)</script>" + "x" * 10_000


@pytest.mark.parametrize(
    ("question", "params"),
    [
        ("cycles", {"limit": HOSTILE}),
        ("cycles", {"include_type_only": HOSTILE}),
        ("cycles", {"level": HOSTILE}),
        ("impact", {"target": "src/util.ts", "max_depth": HOSTILE}),
        ("dependents", {"target": "src/util.ts", "level": "project", "symbol": HOSTILE}),
        ("overview", {"other": HOSTILE}),
    ],
)
def test_no_echo(client, put, question, params):
    snapshot, _ = put("ts-app")
    response = get(client, question, "ts-app", snapshot, **params)
    assert response.status_code == 400
    assert "<script>" not in response.text and "xxxx" not in response.text


PARAMETERS = {
    "dependencies": ["target", "include_type_only", "level", "limit"],
    "dependents": ["target", "symbol", "include_type_only", "follow_barrels", "level", "limit"],
    "impact": ["target", "max_depth", "include_type_only", "follow_barrels", "level", "limit"],
    "neighbors": ["target", "include_type_only", "limit"],
    "cycles": ["include_type_only", "level", "limit"],
    "key_files": ["include_type_only", "limit"],
    "definitions": ["name", "limit"],
    "overview": [],
    "projects": [],
    "components": ["include_type_only"],
}


def test_openapi(client):
    paths = client.app.openapi()["paths"]
    for question, names in PARAMETERS.items():
        listed = paths[f"/api/v1/{question}"]["get"]["parameters"]
        assert [p["name"] for p in listed] == ["repository", "snapshot", *names]
        required = [p["name"] for p in listed if p["required"]]
        assert required == ["repository", "snapshot"] + [n for n in names if n in ("target", "name")]
        by_name = {p["name"]: p["schema"] for p in listed}
        if "limit" in by_name:
            assert (by_name["limit"]["minimum"], by_name["limit"]["maximum"]) == (0, 500)
            assert by_name["limit"]["default"] == (10 if question == "key_files" else 50)
        if "level" in by_name:
            assert by_name["level"]["enum"] == ["file", "project"]


def test_concurrent(client, put):
    from concurrent.futures import ThreadPoolExecutor

    snapshot, _ = put("ts-app")
    alone = {q: get(client, q, "ts-app", snapshot, **p).content for q, p in ROUTES.items()}
    jobs = [q for q in ROUTES for _ in range(2)]
    with ThreadPoolExecutor(8) as pool:
        answers = list(pool.map(lambda q: (q, get(client, q, "ts-app", snapshot, **ROUTES[q]).content), jobs))
    assert all(body == alone[q] for q, body in answers)


# --- 024: change impact ---------------------------------------------------------------------------------------


def post(client, **body):
    return client.post("/api/v1/change_impact", json=body)


def test_change_impact_equals_the_cli(client, put):
    snapshot, graph = put("ts-app")
    response = post(client, repository="ts-app", snapshot=snapshot, targets=["src/util.ts", "README.md"])
    assert response.status_code == 200, response.text
    assert response.content == cli(graph, "change-impact", "src/util.ts", "README.md", "--limit", "50")
    assert response.json()["not_in_graph"] == [{"path": "README.md", "status": "not_in_snapshot"}]


def test_change_impact_errors(client, put):
    snapshot, _ = put("ts-app")
    ok = {"repository": "ts-app", "snapshot": snapshot, "targets": ["src/util.ts"]}
    assert "at least one changed path" in error(post(client, **ok | {"targets": []}), 400, "bad_request")
    assert "targets must be a list" in error(post(client, **ok | {"targets": "src/util.ts"}), 400, "bad_request")
    assert "limit must be between" in error(post(client, **ok | {"limit": 501}), 400, "bad_request")
    assert "max_depth" in error(post(client, **ok | {"max_depth": 0}), 400, "bad_request")
    assert "unknown field: extra" in error(post(client, **ok | {"extra": 1}), 400, "bad_request")
    error(post(client, **ok | {"snapshot": "nope"}), 404, "not_found")
    error(client.post("/api/v1/change_impact", content=b"[1]"), 400, "bad_request")
    error(client.post("/api/v1/change_impact", content=b"{not json"), 400, "bad_request")
    error(client.post("/api/v1/change_impact", content=b"[" * 200_000), 400, "bad_request")  # too deep to parse
    error(post(client, **ok | {"limit": True}), 400, "bad_request")
    error(post(client, **ok | {"max_depth": True}), 400, "bad_request")
    error(post(client, **ok | {"include_type_only": "yes"}), 400, "bad_request")
    error(post(client, **ok | {"targets": ["src/util.ts", 7]}), 400, "bad_request")
    error(client.post("/api/v1/change_impact?limit=5", json=ok), 400, "bad_request")


def test_change_impact_refuses_an_oversized_body(client, put):
    snapshot, _ = put("ts-app")
    body = {"repository": "ts-app", "snapshot": snapshot, "targets": ["x" * 300_000]}
    assert post(client, **body).status_code in (400, 413)
