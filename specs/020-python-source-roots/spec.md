# Feature Specification: Python Source Roots

**Feature Branch**: `020-python-source-roots`

**Created**: 2026-12-02

**Status**: Draft

**Input**: User description: issue #42. The Python resolver looks for modules only at the top of the repository and
in a top-level `src/`. Code that lives deeper (`backend/src/graphora`, `services/x/src`, `fixtures/repos/<name>/repo`)
resolves nothing: at `b8804d6` Graphora's `backend/` has 0 file-to-file links and 1,382 unresolved imports, and the
five `py-*` fixtures have 0 and 48. Source roots are to be found from the repository itself, read as data, never by
running anything.

## Clarifications

### Session 2026-12-02

- Q: An import of a module that only another project in the repository defines: what does it become? → A: It is
  `resolved` when the importing project declares that project as a local dependency (a path or workspace
  dependency in its project file); otherwise it stays unresolved with the new reason `other_project`.
- Q: Code with no project file of its own whose absolute import the project roots cannot find? → A: Look it up
  from the nearest ancestor folder of the importing file that holds the imported top-level package; the edge is
  `heuristic` with the new reason `nearest_root`.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A Python project in a subfolder gets its links (Priority: P1)

A developer analyzes a repository whose Python code is not at the top: Graphora itself (`backend/pyproject.toml`,
code in `backend/src/graphora/`), or a full-stack template (`backend/pyproject.toml`, code in `backend/app/`). Today
every import between the project's own modules is unresolved, so the graph, the components and the web UI show the
backend as a pile of unconnected files, and impact, dependents and cycles say nothing about it. After this feature,
`from graphora.graph.model import Edge` in `backend/src/graphora/graph/queries.py` links to
`backend/src/graphora/graph/model.py`, exactly as it would if the project were at the top of the repository.

**Why this priority**: This is the common layout of full-stack and monorepo repositories, and of Graphora itself.
Without it the Python half of such a repository has no graph at all, while TS/JS and C# in the same repository
are linked.

**Independent Test**: Analyze the new `py-nested-roots` fixture and compare with its hand-written
`expected.json`; analyze Graphora itself and count file-to-file links in `backend/`.

**Acceptance Scenarios**:

1. **Given** `backend/pyproject.toml` and `backend/src/app/service.py`, **When** `backend/src/app/api.py` has
   `from app.service import run`, **Then** the edge goes to `backend/src/app/service.py` with confidence
   `resolved`.
2. **Given** `backend/pyproject.toml` and code in `backend/app/` (no `src/`), **When** `backend/app/main.py`
   has `from app.models import User`, **Then** the edge goes to `backend/app/models.py` with confidence
   `resolved`.
3. **Given** a project's test file `backend/tests/test_api.py` with `from app.api import router`, **When**
   analyzed, **Then** it links to the project's `backend/src/app/api.py`: tests belong to the project whose
   folder holds them.
4. **Given** a repository whose only `pyproject.toml` is at the top (as today's fixtures), **When** analyzed,
   **Then** the graph is identical to today's except for the analyzer version.
5. **Given** `from requests import get` and `import os` in a nested project, **When** analyzed, **Then** they
   stay external (`third_party` and `stdlib`), as today.

---

### User Story 2 - Two projects never resolve into each other by accident (Priority: P1)

A monorepo has `services/billing/pyproject.toml` and `services/users/pyproject.toml`, and both have a top-level
package `app`. `from app.db import session` in billing must link to billing's `app/db.py`, never to users'.
Graphora's `fixtures/repos/*/repo` folders are separate projects in the same way: one fixture must never link into
another.

**Why this priority**: A wrong link is worse than a missing one: impact and agents would report changes
spreading between services that do not share code. The constitution forbids guessing a target.

**Independent Test**: The `py-nested-roots` fixture has two projects with the same top-level module; check every
import lands in its own project.

**Acceptance Scenarios**:

1. **Given** two projects that both define `app.db`, **When** a file in the first imports `app.db`, **Then** the
   edge goes to the first project's file.
2. **Given** a file in the first project imports a module that exists only in the second project, and the first
   project's `pyproject.toml` declares the second as a path dependency (`users @ file:../users`) or a workspace
   member, **When** analyzed, **Then** the edge goes to the second project's file with confidence `resolved`.
3. **Given** the same import with no such declaration, **When** analyzed, **Then** the edge is unresolved with
   reason `other_project`: Python finds the module only if that project happens to be installed.
4. **Given** a project nested inside another (`tools/pyproject.toml` inside a repository with a top-level
   `pyproject.toml`), **When** a file under `tools/` is analyzed, **Then** it resolves against `tools/` first:
   the nearest project that contains the file is its project.

---

### User Story 3 - Python folders without a project file (Priority: P2)

Several folders hold Python code with no `pyproject.toml`, `setup.cfg` or `setup.py`: scripts folders, examples,
and Graphora's own fixtures `py-cycles/repo`, `py-flat/repo`, `py-barrels/repo` and `py-dynamic/repo`. Each
resolves fully when analyzed on its own, but inside the Graphora repository `from loop import b` in
`fixtures/repos/py-cycles/repo/loop/a.py` is unresolved, because nothing says that `repo/` is where Python starts.

**Why this priority**: It affects example and fixture folders more than application code, which usually has a
project file. The rule changes what counts as a fact, so it needs a deliberate decision.

**Independent Test**: Analyze Graphora itself and check the `py-*` fixtures against the rule in FR-008.

**Acceptance Scenarios**:

1. **Given** `fixtures/repos/py-cycles/repo/loop/a.py` with `from loop import b` and no project file above it
   except the repository's own, **When** analyzed, **Then** the edge goes to `fixtures/repos/py-cycles/repo/loop/b.py`
   with confidence `heuristic` and reason `nearest_root`: `repo/` is the nearest folder above the file that holds
   a package `loop`.
2. **Given** the import names a package that no ancestor folder of the file holds, **When** analyzed, **Then** it
   stays unresolved `not_found`, as today.
3. **Given** two ancestor folders hold the package, **When** analyzed, **Then** the nearest one is used: that is
   the folder a script in that tree is most likely run from, and the edge says `heuristic`, not `resolved`.

---

### Edge Cases

- A project file that cannot be parsed: the folder still counts as a project (the file exists); the analysis
  warns about the file, as for an unreadable `tsconfig.json` today.
- `pyproject.toml` with no Python packaging section at all (only tool settings such as `[tool.ruff]`): it still
  marks a project; Python tools treat that folder as the project root.
- A project with both its own top-level package and a `src/` folder: modules are looked up in `src/` first,
  then in the project folder, as with today's two repository roots.
- A project whose packaging settings name a different source folder (for example `packages = ["lib/foo"]` or
  `package-dir = {"" = "lib"}`): that folder is a root of the project as well.
- A project file outside the analyzed folder (the repository is analyzed from a subfolder): not visible, so
  not used.
- Relative imports (`from . import x`, `from ..util import y`): they keep working from the file's own folder and
  never cross out of the file's project root; going above it is `relative_beyond_top`, as going above the
  repository is today.
- Folders with names that are not Python identifiers (`py-cycles`, `my app`): they can be a project root, they
  just cannot be part of a dotted module name.
- Skipped folders (`.venv`, `node_modules`, `site-packages`, nested git repositories): their project files are
  never read, as their code is never analyzed.
- The same snapshot analyzed twice gives the same roots and a byte-identical graph.

## Requirements *(mandatory)*

### Functional Requirements

**Projects and roots**

- **FR-001**: A folder that contains `pyproject.toml`, `setup.cfg` or `setup.py` MUST be treated as a Python
  project. These files are read as data and never executed (`setup.py` is not run; only its presence counts).
- **FR-002**: The roots of a project MUST be its `src/` folder when that exists, then the project folder itself.
  Folders named explicitly as source folders in `pyproject.toml` or `setup.cfg` packaging settings (setuptools
  `package-dir` and `packages.find.where`, hatch wheel `packages`, poetry `packages`) MUST be added as roots of
  that project when they exist in the analyzed tree.
- **FR-003**: The top of the analyzed folder MUST always be a project (with or without a project file), so
  repositories laid out as today resolve exactly as today.
- **FR-004**: The project of a Python file MUST be the nearest project folder that contains it.

**Resolution**

- **FR-005**: An absolute import in a file MUST be looked up in the roots of the file's own project, in the
  order of FR-002. The first root that has the module wins, as Python does along its search path.
- **FR-006**: A module defined by a different project MUST NOT be chosen when the file's own project defines a
  module with the same dotted name.
- **FR-007**: An import of a module that the file's own project does not define MUST be looked up in the
  projects that the file's project declares as local dependencies, read as data from its project file: a
  dependency with a local path (`name @ file:../users` in the project's dependencies, `{ path = "../users" }` in
  `[tool.uv.sources]` or `[tool.poetry.dependencies]`) or a uv workspace member (`[tool.uv.workspace] members`)
  marked `{ workspace = true }`. A path that leaves the analyzed folder is ignored. The first declared project
  (in declaration order) that defines the module gives a `resolved` edge. When no declared project defines it
  but another project in the repository does, the edge MUST be unresolved with the new reason `other_project`.
- **FR-008**: When an absolute import is found neither in the file's project roots (FR-005) nor in its declared
  dependencies (FR-007), the ancestor folders of the importing file MUST be checked from the nearest up to (and
  not including) the file's project root: the first folder that holds the imported module gives an edge with
  confidence `heuristic` and the new reason `nearest_root`. Ancestor folders above the file's project root are
  never used, so this never crosses into another project.
- **FR-009**: Imports that are external today (standard library, third-party) MUST stay external. A name that
  exists only as a local module somewhere in the repository MUST NOT be classified as third-party (as today).
- **FR-010**: Every edge MUST keep its provenance (file, line, commit, extractor, snippet hash); a `resolved`
  edge MUST only come from a rule that proves the target, never from FR-008's inference.

**Versions and data**

- **FR-011**: The Python resolver version MUST change, so stored analyses made by the previous version are
  reported as made by an older version and analyzed again, as for earlier resolver changes.
- **FR-012**: The graph format MUST list the new reasons `other_project` (unresolved) and `nearest_root`
  (heuristic), and its version MUST be raised, with every consumer (loader, store, queries, MCP, web UI)
  accepting it in the same change. Graphs of the previous version are rejected with the existing "version not
  supported" message.

**Tests**

- **FR-013**: A new hand-written golden fixture `py-nested-roots` MUST cover: a project in a subfolder with
  `src/`, a project in a subfolder without `src/`, two projects with the same top-level module, a test folder
  inside a project, a nested project, a relative import that would leave its project, a project naming its
  source folder in its packaging settings, an import across projects with and without a declared local dependency
  (FR-007), and a folder without a project file holding its own package (FR-008).
- **FR-014**: Existing fixtures' hand-written `expected.json` and `queries.json` files MUST stay unchanged, except
  where a project file they already contain now decides the roots. `mixed-fullstack` has `backend/pyproject.toml`,
  so `backend/app/api.py:10` `from app import models` becomes `resolved`, and `:3` `from backend.app import models`
  becomes unresolved `not_found`, since no root of the `backend` project holds `backend.app`. Each such change is
  made by hand.

### Key Entities

- **Python project**: a folder holding `pyproject.toml`, `setup.cfg` or `setup.py`, plus the top of the analyzed
  folder. Every Python file belongs to exactly one: the nearest that contains it.
- **Local dependency**: another project of the same repository that a project's file names with a local path
  or as a workspace member; its modules may be imported as facts.
- **Source root**: a folder from which a project's absolute imports are looked up (`src/`, the project folder,
  folders named in packaging settings), in a fixed order.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On Graphora itself, `backend/` goes from 0 file-to-file links to linking at least 95% of its
  internal `graphora.*` imports, and its unresolved imports drop from 1,382 to only those that really have no
  target (for example pytest helpers placed on the path at run time).
- **SC-002**: On the `py-nested-roots` fixture every hand-written edge matches, and no import links into a
  different project than the one its rule allows.
- **SC-003**: All existing golden fixtures pass; their `expected.json` change only where FR-014 allows.
- **SC-004**: Analyzing the same snapshot twice gives a byte-identical graph.
- **SC-005**: Analysis time of a 5,000-file Python repository stays within the existing performance limits.
- **SC-006**: In the web UI, the `backend` component of Graphora shows links between its files instead of an
  unconnected grid.

## Assumptions

- The Python adapter and resolver are Ulyana's area, and the graph format is shared
  (`docs/product/team-workflow.md`); format changes need her agreement before merge, as in 017.
- Tests that import helpers placed on the path by the test runner (`from conftest import …`, pytest's
  `rootdir` insertion) stay unresolved; reading test runner settings is out of scope.
- `setup.py` is only a marker: its arguments (`package_dir=…`) are code and are not read.
- Out of scope: namespace packages spread over several roots, `.pth` files, `PYTHONPATH` from environment or
  CI files, and editable installs.
- Python files whose project is the top of the repository resolve as today; FR-008 only adds `heuristic` edges
  where today there are unresolved ones, and never changes an existing `resolved` edge.
- In `py-nested-roots` and in Graphora itself, the existing fixtures' graphs keep their edges; analyzing
  Graphora gives the `py-*` fixtures `heuristic` `nearest_root` links, which is expected.
