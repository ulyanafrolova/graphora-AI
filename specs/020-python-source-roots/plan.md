# Implementation Plan: Python Source Roots

**Branch**: `020-python-source-roots` | **Date**: 2026-12-02 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/020-python-source-roots/spec.md`

## Summary

The Python resolver stops assuming one project at the top of the repository. A new reader finds Python projects
(folders with `pyproject.toml`, `setup.cfg` or `setup.py`, plus the top of the analyzed folder), their source roots
and their local dependencies, all read as data. Each file resolves absolute imports in the roots of its own
project, then in its declared local dependencies (`resolved`), then reports a module of another project as
unresolved `other_project`, then looks in its ancestor folders below its project root (`heuristic`
`nearest_root`). Relative imports are computed inside the file's own root. The graph format goes to version 10
for the two new reasons; the resolver goes to 0.4.0, so stored analyses are made again.

## Technical Context

**Language/Version**: Python 3.12 (`uv`)

**Primary Dependencies**: standard library `tomllib` and `configparser` for project files; no new dependencies

**Storage**: PostgreSQL store (005) keeps whole graph documents; no table change. Analyses of schema 9 or resolver
0.3.0 are not reused (`store._reusable`)

**Testing**: pytest; new golden fixture `py-nested-roots` with hand-written `expected.json`; unit tests for the
project reader and resolver

**Target Platform**: CLI, HTTP API, MCP server, web UI (generated types)

**Project Type**: CLI + library + services

**Performance Goals**: no measurable change on the 5,000-file performance tests (root lookup is a dict lookup per
root; projects are found once per analysis)

**Constraints**: never execute analyzed code (`setup.py` is a marker only); deterministic output; no guessing
(constitution I, II, IV)

**Scale/Scope**: 1 new module (`resolve/pyprojects.py`), changes in `resolve/python.py`, `resolve/http.py`,
`graph/build.py`, `graph/model.py`, `graph/serialize.py`, schema, generated frontend types, 1 new fixture

## Constitution Check

| Principle | Check |
|---|---|
| I. Never execute analyzed code | Pass. Project files are parsed as TOML/INI; `setup.py` is only checked for presence. |
| II. Deterministic output | Pass. Projects, roots and dependencies are sorted or kept in file order; lookup order is fixed (R3). |
| III. Provenance on every edge | Pass. Edges keep file, line, commit, extractor, snippet hash; only target and confidence change. |
| IV. Honest confidence | Pass. `resolved` only when a root or a declared local dependency holds the module; the ancestor lookup is `heuristic` `nearest_root`; a module only another project defines is `unresolved` `other_project`. |
| V. Facts by code | Pass. Pure resolver code. |
| VII. One graph query layer | Pass. No query changes; schema v10 accepted by loader, store, queries, MCP and UI in this change. |
| VIII. Golden tests | Pass. New hand-written `py-nested-roots`; existing `expected.json` unchanged (FR-014). |

Shared files (`schema/graph.schema.json`) and Ulyana's area (`resolve/python.py`) change in this pull request, as in
017; the pull request needs her agreement before merge.

Post-design re-check: still passes; no deviations, Complexity Tracking not needed.

## Project Structure

### Documentation (this feature)

```text
specs/020-python-source-roots/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── graph-format.md
│   └── resolution.md
└── tasks.md
```

### Source Code (repository root)

```text
schema/graph.schema.json                 v10: reasons `other_project` (unresolved), `nearest_root` (heuristic)
backend/src/graphora/
├── resolve/pyprojects.py                new: find projects, roots, local dependencies (data only)
├── resolve/python.py                    per-root module index, project-aware lookup, Target.confidence, 0.4.0
├── resolve/http.py                      route imports resolved with the same projects
├── graph/build.py                       read project files, pass projects, edge confidence from Target, warnings
├── graph/model.py                       new reasons in the Literal types
├── graph/serialize.py                   SCHEMA_VERSION = 10
backend/tests/
├── unit/test_pyprojects.py              new
├── unit/test_python_resolve*.py         nested roots, clashes, dependencies, nearest_root
├── unit/extractor_versions.json         python-resolver@0.4.0
├── tests referring to schema 9          → 10
fixtures/repos/py-nested-roots/          new: repo/, expected.json (hand-written)
frontend/src/api/graph.gen.ts            regenerated from the schema
```

**Structure Decision**: existing backend layout; one new resolver module next to `tsconfig.py`, which plays the
same role for TS/JS.
