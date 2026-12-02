# Tasks: Python Source Roots

**Input**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md),
[contracts/](contracts/)

Tests come first in each phase; one commit per task.

## Phase 1: Setup

- [X] T001 Graph format v10: reasons `other_project` (unresolved) and `nearest_root` (heuristic) in
  `schema/graph.schema.json`, `backend/src/graphora/graph/model.py`; `SCHEMA_VERSION = 10` in
  `backend/src/graphora/graph/serialize.py`; tests that pin version 9 → 10 (`tests/contract/test_schema.py`,
  `tests/unit/test_serialize.py`, `test_load.py`, `test_overview.py`, integration tests, `tests/e2e_server.py`)
- [X] T002 [P] Regenerate `frontend/src/api/graph.gen.ts` (`npm run gen:types`)

## Phase 2: Foundational — projects as data

- [X] T003 Unit tests `backend/tests/unit/test_pyprojects.py`:
  - markers (`pyproject.toml`, `setup.cfg`, `setup.py`) and the top project;
  - roots order: packaging settings, then `src/`, then the folder (setuptools `package-dir` and `where`,
    `setup.cfg`, hatch `packages`, poetry `packages`);
  - nearest owner;
  - local dependencies (`file:` URLs, uv `path`, uv workspace members, poetry `path`; paths outside or to
    non-projects ignored);
  - unparsable files listed as invalid
- [X] T004 `backend/src/graphora/resolve/pyprojects.py`: `PyProject`, `PyProjects`, `read_projects(files, read)`
  per research R1, R2, R4, R6

## Phase 3: User Story 1 — a project in a subfolder gets its links (P1)

- [X] T005 [US1] Unit tests in `backend/tests/unit/test_python_resolve_roots.py`:
  - nested project with `src/` and without;
  - tests folder inside a project;
  - top-level project unchanged;
  - externals unchanged;
  - relative imports inside a nested root, and `relative_beyond_top` at the project root
- [X] T006 [US1] `backend/src/graphora/resolve/python.py`:
  - per-root module indexes for files owned by each project;
  - `build_index(paths, projects)`;
  - lookup steps 1 and 5;
  - relative imports per R5;
  - `Target.confidence`;
  - `RESOLVER_VERSION = "0.4.0"`
- [X] T007 [US1] `backend/src/graphora/graph/build.py`:
  - read projects from the walked bytes;
  - pass them to `build_index`;
  - edge confidence from `Target`;
  - invalid project files in warnings and `parse_error`
- [X] T008 [US1] `backend/src/graphora/resolve/http.py`: route imports resolved with the same projects
- [X] T009 [US1] Extractor version lock `backend/tests/unit/extractor_versions.json`: `python-resolver@0.4.0`

## Phase 4: User Story 2 — projects never resolve into each other (P1)

- [X] T010 [US2] Unit tests:
  - same top-level module in two projects;
  - declared `file:`, uv path and uv workspace dependencies → `resolved`;
  - undeclared → `other_project`;
  - nested project resolves against itself first
- [X] T011 [US2] Lookup steps 2 and 3 in `resolve/python.py`

## Phase 5: User Story 3 — folders without a project file (P2)

- [X] T012 [US3] Unit tests:
  - `from loop import b` in `repo/loop/a.py` → `heuristic` `nearest_root`;
  - nearest of two ancestors;
  - stops below the project folder;
  - top name there but module missing → `not_found`
- [X] T013 [US3] Lookup step 4 in `resolve/python.py`

## Phase 6: Golden fixture and polish

- [X] T014 New fixture `fixtures/repos/py-nested-roots/repo` and hand-written `expected.json`, covering FR-013
- [X] T015 Golden tests: all existing `expected.json` unchanged; full backend suite; ruff
- [X] T016 Measure on Graphora itself (quickstart): backend file-to-file edges, unresolved count; note the numbers
  in the PR
- [X] T017 Docs: `CLAUDE.md` (Python resolution note), README if it describes roots; frontend checks and e2e
  (types)

## Dependencies

T001 → T003/T004 → US1 (T005–T009) → US2 (T010–T011) → US3 (T012–T013) → T014–T017. T002 any time after T001.
