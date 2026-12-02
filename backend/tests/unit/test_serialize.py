import dataclasses
import hashlib
import json

import pytest

from graphora.graph.model import (
    AssetNode,
    CoverageFile,
    Definition,
    Edge,
    Export,
    ExternalNode,
    FileHistory,
    FileNode,
    GraphDocument,
    History,
    ProjectNode,
    Skipped,
    UnresolvedNode,
)
from graphora.graph.serialize import dumps, edge_id, to_dict

SNAP = "content:0123456789abcdef"


def _edge(source, target, line, column=1, symbol=None, confidence="resolved", reason=None, **extra):
    return Edge(source, target, symbol, line, column, SNAP, confidence, reason, "python-adapter@0.2.0", "sha256:0000000000000000", **extra)


def _doc():
    return GraphDocument(
        snapshot=SNAP,
        extractors={"python-resolver": "0.2.0", "python-adapter": "0.2.0"},
        nodes=(
            UnresolvedNode("x", "python"),
            FileNode("b.py", "python", (Definition("function", "z", 9), Definition("class", "A", 2), Definition("method", "A.m", 2))),
            ExternalNode("requests", "python", "third_party"),
            FileNode("a.py", "python"),
        ),
        edges=(
            _edge("file:b.py", "file:a.py", 3),
            _edge("file:a.py", "ext:python:requests", 5, symbol="b"),
            _edge("file:a.py", "ext:python:requests", 5, symbol="a"),
            _edge("file:a.py", "unresolved:python:x", 2, confidence="unresolved", reason="dynamic", form="dynamic"),
            _edge("file:a.py", "ext:python:requests", 2, column=9),
        ),
        files=(CoverageFile("b.py", "python", "analyzed"), CoverageFile("README.md", None, "not_code"), CoverageFile("a.py", "python", "analyzed", ("unreadable", "parse_error"))),
        skipped=(Skipped(".venv", "excluded_dir"), Skipped(".git", "excluded_dir")),
    )


def _ts_doc():
    extractor = "js-adapter@0.1.0"
    h = "sha256:0000000000000000"
    return GraphDocument(
        snapshot=SNAP,
        extractors={"js-adapter": "0.1.0"},
        nodes=(
            FileNode(
                "i.ts",
                "typescript",
                (Definition("class", "C", 3, ("default", "C")), Definition("function", "f", 1, ())),
                (Export("x", "x", 7), Export("b", "a", 5), Export("b", "a", 2)),
            ),
            FileNode("m.ts", "typescript"),
            AssetNode("s.css"),
        ),
        edges=(
            Edge("file:i.ts", "file:m.ts", "a", 4, 1, SNAP, "resolved", None, extractor, h, type="reexports", alias="c"),
            Edge("file:i.ts", "file:m.ts", "a", 4, 1, SNAP, "resolved", None, extractor, h, type="reexports", alias="b"),
            Edge("file:i.ts", "asset:s.css", None, 1, 1, SNAP, "resolved", None, extractor, h),
        ),
        files=(),
        skipped=(),
    )


def _node(d, node_id):
    return next(n for n in d["nodes"] if n["id"] == node_id)


def test_schema_version_10():
    assert to_dict(_doc())["schema_version"] == 10


def test_history_not_collected_by_default():
    assert to_dict(_doc())["history"] == {
        "status": "not_available",
        "reason": "not_collected",
        "commit": None,
        "window_start": None,
        "newest": None,
        "oldest": None,
        "commits_read": 0,
        "merges_skipped": 0,
        "shallow_skipped": 0,
        "local_changes": False,
        "files": [],
    }


def test_history_fields():
    history = History(
        "partial", None, "b" * 40, "2025-01-01T00:00:00Z", "2026-01-01T00:00:00Z", "2025-06-01T00:00:00Z",
        7, 2, 1, True, (FileHistory("a.py", 3, 2), FileHistory("b.py", 1, 1)),
    )
    out = to_dict(dataclasses.replace(_doc(), history=history))["history"]
    assert out["status"] == "partial" and out["commit"] == "b" * 40 and out["local_changes"] is True
    assert (out["commits_read"], out["merges_skipped"], out["shallow_skipped"]) == (7, 2, 1)
    assert out["files"] == [{"path": "a.py", "commits": 3, "authors": 2}, {"path": "b.py", "commits": 1, "authors": 1}]


def test_extractors_include_history_reader():
    from graphora.graph.build import current_extractors

    assert current_extractors()["history-reader"] == "1.0.0"


def test_sort_orders():
    d = to_dict(_doc())
    assert [n["id"] for n in d["nodes"]] == ["ext:python:requests", "file:a.py", "file:b.py", "unresolved:python:x"]
    keys = [(e["source"], e["line"], e["column"], e["target"], e["symbol"] or "", e.get("alias") or "", e["type"]) for e in d["edges"]]
    assert keys == sorted(keys)
    b = _node(d, "file:b.py")
    assert [(x["line"], x["name"]) for x in b["definitions"]] == [(2, "A"), (2, "A.m"), (9, "z")]
    assert [f["path"] for f in d["coverage"]["files"]] == ["README.md", "a.py", "b.py"]
    assert [s["path"] for s in d["coverage"]["skipped"]] == [".git", ".venv"]
    assert d["coverage"]["files"][1]["flags"] == ["parse_error", "unreadable"]


def test_alias_in_sort_order():
    d = to_dict(_ts_doc())
    assert [e.get("alias") for e in d["edges"]] == [None, "b", "c"]


def test_summary():
    s = to_dict(_doc())["coverage"]["summary"]
    assert s == {"analyzed": 2, "detected_only": 0, "not_code": 1, "skipped": 2, "by_language": {"python": 2}}


def test_edge_id():
    e = _edge("file:a.py", "file:b.py", 3, column=4, symbol=None)
    expected = "e:" + hashlib.sha256(b"file:a.py|3|4|file:b.py|||imports").hexdigest()[:16]
    assert edge_id(e) == expected
    assert edge_id(_edge("file:a.py", "file:b.py", 3, column=4, symbol="f")) != expected


def test_edge_id_includes_alias_and_type():
    a, b, _ = _ts_doc().edges
    assert edge_id(a) != edge_id(b)
    expected = "e:" + hashlib.sha256(b"file:i.ts|4|1|file:m.ts|a|c|reexports").hexdigest()[:16]
    assert edge_id(a) == expected


def test_edge_fields():
    d = to_dict(_ts_doc())
    for e in d["edges"]:
        assert e["form"] == "static" and e["type_only"] is False
        assert ("alias" in e) == (e["type"] == "reexports")
    dynamic = next(e for e in to_dict(_doc())["edges"] if e["confidence"] == "unresolved")
    assert dynamic["form"] == "dynamic" and "alias" not in dynamic


def test_reason_only_on_unresolved():
    d = to_dict(_doc())
    for e in d["edges"]:
        assert ("reason" in e) == (e["confidence"] == "unresolved")


def test_python_file_has_no_export_fields():
    b = _node(to_dict(_doc()), "file:b.py")
    assert b["language"] == "python" and "exports" not in b
    assert all("exported_as" not in x for x in b["definitions"])


def test_ts_file_export_fields():
    d = to_dict(_ts_doc())
    i = _node(d, "file:i.ts")
    assert i["language"] == "typescript"
    assert [x["exported_as"] for x in i["definitions"]] == [[], ["C", "default"]]
    assert i["exports"] == [
        {"name": "b", "local": "a", "line": 2},
        {"name": "b", "local": "a", "line": 5},
        {"name": "x", "local": "x", "line": 7},
    ]
    assert _node(d, "file:m.ts")["exports"] == []


def test_ecosystem_ids():
    d = to_dict(_doc())
    assert _node(d, "ext:python:requests") == {
        "id": "ext:python:requests", "kind": "external", "name": "requests", "ecosystem": "python", "category": "third_party",
    }
    assert _node(d, "unresolved:python:x") == {"id": "unresolved:python:x", "kind": "unresolved", "reference": "x", "ecosystem": "python"}
    assert ExternalNode("react", "npm", "third_party").id == "ext:npm:react"
    assert UnresolvedNode("./x", "npm").id == "unresolved:npm:./x"


def test_asset_node():
    assert _node(to_dict(_ts_doc()), "asset:s.css") == {"id": "asset:s.css", "kind": "asset", "path": "s.css"}


def test_dumps_canonical():
    raw = dumps(_doc())
    assert raw.endswith(b"}\n") and not raw.endswith(b"\n\n")
    assert b"\r" not in raw
    assert raw == dumps(_doc())
    parsed = json.loads(raw)
    assert json.dumps(parsed, sort_keys=True, ensure_ascii=False, indent=2).encode() + b"\n" == raw


def test_non_ascii_not_escaped():
    doc = GraphDocument(SNAP, {"python-adapter": "0.2.0"}, (FileNode("ü.py", "python"),), (), (), ())
    assert "ü.py".encode() in dumps(doc)


# --- v4: C# (specs/007-csharp-analysis/data-model.md) ----------------------------------------------------------


def _cs_doc():
    a, h = "csharp-adapter@0.1.0", "sha256:0000000000000000"
    return GraphDocument(
        snapshot=SNAP,
        extractors={"csharp-adapter": "0.1.0"},
        nodes=(
            FileNode("App/P.cs", "csharp", (Definition("record", "App.R", 2),), None, "project:App/App.csproj"),
            FileNode("Loose.cs", "csharp"),
            ProjectNode("App/App.csproj"),
        ),
        edges=(
            Edge("file:App/P.cs", "file:Loose.cs", "App.X", 1, 1, SNAP, "resolved", None, a, h, alias="J", directive="using_alias", global_using=False),
            Edge("project:App/App.csproj", "ext:nuget:Serilog", "Serilog", 4, 5, SNAP, "heuristic", "msbuild_condition", "csproj-reader@0.1.0", h, type="package_reference"),
        ),
        files=(),
        skipped=(),
    )


def test_csharp_file_and_project_nodes():
    d = to_dict(_cs_doc())
    assert _node(d, "file:App/P.cs") == {
        "id": "file:App/P.cs",
        "kind": "file",
        "path": "App/P.cs",
        "language": "csharp",
        "definitions": [{"kind": "record", "name": "App.R", "line": 2}],
        "project": "project:App/App.csproj",
    }
    assert _node(d, "file:Loose.cs")["project"] is None
    assert _node(d, "project:App/App.csproj") == {"id": "project:App/App.csproj", "kind": "project", "path": "App/App.csproj"}


def test_directive_fields_only_on_csharp_using_edges():
    using, package = sorted(to_dict(_cs_doc())["edges"], key=lambda e: e["source"])
    assert (using["directive"], using["global_using"], using["alias"]) == ("using_alias", False, "J")
    assert "directive" not in package and "global_using" not in package
    assert package["reason"] == "msbuild_condition"


@pytest.mark.parametrize(
    "confidence, reason, extra",
    [
        ("resolved", "not_found", {}),
        ("heuristic", None, {}),
        ("heuristic", "not_found", {}),
        ("unresolved", "partial_type", {}),
        ("resolved", None, {"directive": "using"}),
        ("resolved", None, {"global_using": False}),
        ("resolved", None, {"directive": "using_alias", "global_using": False}),
        ("resolved", None, {"directive": "using", "global_using": False, "alias": "X"}),
        ("resolved", None, {"directive": "using", "global_using": False, "type": "project_reference"}),
    ],
)
def test_edge_rules(confidence, reason, extra):
    with pytest.raises(ValueError):
        Edge("file:a.cs", "file:b.cs", None, 1, 1, SNAP, confidence, reason, "csharp-adapter@0.1.0", "sha256:0000000000000000", **extra)


def test_type_reference_rules_and_count():
    with pytest.raises(ValueError):
        Edge("file:a.cs", "file:b.cs", "B", 1, 1, SNAP, "resolved", None, "csharp-adapter@0.2.0", "sha256:0000000000000000", type="type_reference", alias="X")
    doc = GraphDocument(SNAP, {}, (), (), (CoverageFile("a.cs", "csharp", "analyzed", (), 3), CoverageFile("b.py", "python", "analyzed")), ())
    files = to_dict(doc)["coverage"]["files"]
    assert files[0]["unresolved_type_names"] == 3 and "unresolved_type_names" not in files[1]


def test_alias_on_python_imports_only():
    h = "sha256:0000000000000000"
    e = Edge("file:a.py", "file:b.py", "f", 1, 1, SNAP, "resolved", None, "python-adapter@0.4.0", h, alias="g")
    assert to_dict(GraphDocument(SNAP, {}, (), (e,), (), ()))["edges"][0]["alias"] == "g"
    with pytest.raises(ValueError):
        Edge("file:a.ts", "file:b.ts", "f", 1, 1, SNAP, "resolved", None, "js-adapter@0.2.0", h, alias="g")
    with pytest.raises(ValueError):
        Edge("file:a.py", "file:b.py", "f", 1, 1, SNAP, "resolved", None, "python-adapter@0.4.0", h, alias="f")


def test_http_call_route_line_round_trip():
    """015: route_line is written for http_call edges and read back; other edges have no such key."""
    from graphora.graph.load import loads
    from graphora.graph.serialize import SCHEMA_VERSION

    assert SCHEMA_VERSION == 10
    http = Edge("file:a.ts", "file:b.py", "GET /x", 2, 1, SNAP, "heuristic", "http_route", "http-bridge@0.1.0",
                "sha256:0000000000000000", type="http_call", route_line=8)
    doc = GraphDocument(
        snapshot=SNAP,
        extractors={"http-bridge": "0.1.0"},
        nodes=(FileNode("a.ts", "typescript", (), ()), FileNode("b.py", "python")),
        edges=(http,),
        files=(CoverageFile("a.ts", "typescript", "analyzed"), CoverageFile("b.py", "python", "analyzed")),
        skipped=(),
    )
    data = to_dict(doc)
    assert data["edges"][0]["route_line"] == 8
    assert "route_line" not in to_dict(_doc())["edges"][0]
    assert loads(dumps(doc)).edges == (http,)
    with pytest.raises(ValueError):
        _edge("file:a.py", "file:b.py", 1, route_line=3)



@pytest.mark.parametrize(
    "fields",
    [
        dict(confidence="heuristic", reason="namespace_spread", target="file:b.py", route_line=3),
        dict(confidence="heuristic", reason="http_route", target="ext:npm:b", route_line=None),
        dict(confidence="unresolved", reason="not_found", target="unresolved:npm:x", route_line=None),
        dict(confidence="unresolved", reason="relative_beyond_top", target="unresolved:http:GET /x", route_line=None),
        dict(confidence="heuristic", reason="http_route", target="file:b.py", route_line=3, form="dynamic"),
        dict(confidence="heuristic", reason="http_route", target="file:b.py", route_line=3, type_only=True),
        dict(confidence="heuristic", reason="http_route", target="file:b.py", route_line=3, type="imports"),
    ],
)
def test_model_rejects_what_schema_v8_rejects(fields):
    """013 review: `load` validates with the model, so the model must hold the schema's http_call rules."""
    values = dict(type="http_call") | fields
    target, confidence, reason = values.pop("target"), values.pop("confidence"), values.pop("reason")
    with pytest.raises(ValueError):
        Edge("file:a.ts", target, "GET /x", 1, 1, SNAP, confidence, reason, "http-bridge@0.1.0", "sha256:0000000000000000", **values)
