# Feature Specification: Components that Mean Something

**Feature Branch**: `022-components`

**Created**: 2026-12-02

**Status**: Draft

**Input**: User description: issue #46. On Graphora's own graph the components of feature 019 are hard to read:
- code and its tests sit in one component (`backend · 4` is `agents/`, `verify/` and twenty `test_agents_*` files);
- names are the bare common folder (`backend`, `backend · 2` … `backend · 6`);
- files without links are grouped by their first folder, so `fixtures/repos` mixes five unrelated fixtures.

Components should follow the structure a developer sees: projects, the code areas inside them, and their tests.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Tests are their own component (Priority: P1)

A developer opens the System level of a repository with tests. Today every test file sits inside the component of
the code it imports, and in the web UI the component level is mostly test files. After this feature each project's
test files form one component of their own (`backend/tests`). It is linked to the components it tests, so "what
covers `agents`" is one link away and the code components show only code.

**Why this priority**: Tests are often half of the files. Mixed into code components they hide the architecture,
and they make every component look connected to everything.

**Independent Test**: Ask `components` on the hand-written query fixtures and on Graphora itself. No component
holds both test and non-test files.

**Acceptance Scenarios**:

1. **Given** `backend/pyproject.toml`, `backend/src/app/a.py` and `backend/tests/test_a.py` importing `a.py`,
   **When** components are asked, **Then** `backend/tests/test_a.py` is in a component named `backend/tests`
   and `a.py` is not, and a link goes from the tests component to the code component.
2. **Given** test files named `test_x.py`, `x_test.py`, `x.test.ts`, `x.spec.tsx`, or inside a `test`, `tests` or
   `__tests__` folder, **When** components are asked, **Then** each is in its project's tests component.
3. **Given** a project with no test files, **When** components are asked, **Then** there is no tests component for
   it.

---

### User Story 2 - Projects never share a component (Priority: P1)

A monorepo has `services/billing` and `services/users` (each with its own `pyproject.toml`), a `frontend` with
`package.json`, and Graphora-style fixture folders. Today a community can span projects, and unlinked files of
different projects join one component by their first folder. After this feature a component never holds files of
two projects.

**Why this priority**: A component that mixes projects says that unrelated code belongs together, which is false.

**Independent Test**: The `fixtures/repos/*` projects of Graphora each have their own components.

**Acceptance Scenarios**:

1. **Given** two projects each with unlinked files under `fixtures/repos/a/` and `fixtures/repos/b/`, **When**
   components are asked, **Then** the files of `a` and `b` are in different components.
2. **Given** files linked across two projects, **When** components are asked, **Then** they still land in their own
   projects' components, joined by a link.

---

### User Story 3 - Names say what is inside (Priority: P2)

Component names come from the files they hold. When the files share only a broad folder (`backend`) but most of
them are in one area (`backend/src/graphora/agents`), the name is that area.

**Why this priority**: The web UI shows the name on every circle; `backend · 4` tells nothing.

**Independent Test**: Unit cases for the naming rule; Graphora's backend components get distinct folder names.

**Acceptance Scenarios**:

1. **Given** a component of 14 files, 10 in `backend/src/graphora/agents` and 4 in `backend/src/graphora/verify`,
   **When** named, **Then** the name is `backend/src/graphora/agents`.
2. **Given** a component evenly spread over two folders, **When** named, **Then** the name is their common folder.
3. **Given** two components that would get the same name, **When** named, **Then** the second gets ` · 2`, as
   today.

### Edge Cases

- A repository with no project file: everything belongs to the top project, as today.
- Nested projects: a file belongs to the nearest project folder that contains it.
- Test files of a project linked to nothing: still in the tests component.
- A test helper that is not itself a test (`tests/conftest.py`, `tests/helpers.py`): it is under a `tests`
  folder, so it is in the tests component.
- Same input, same components, ids and names.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: A project MUST be the top of the analyzed folder or a folder holding `pyproject.toml`, `setup.cfg`,
  `setup.py`, `package.json` or a `*.csproj` file (any file listed in the snapshot's coverage). Every file belongs to
  the nearest project that contains it.
- **FR-002**: A file MUST be a test file when a folder on its path is named `test`, `tests` or `__tests__` or ends
  in `.Tests`, or its name matches `test_*.py`, `*_test.*`, `*.test.*` or `*.spec.*`.
- **FR-003**: The test files of a project MUST form one component, and no other component may hold test files. It
  is named `<project>/tests` (`tests` for the top project), or the project folder when that is itself a test
  folder (`tests/Core.Tests`), whatever folders the test files are in.
- **FR-004**: Communities MUST be found per project over its non-test files, with the same algorithm and fixed seed
  as today. Unlinked non-test files MUST join a community of their own project whose folder holds them, else a
  component per project and first folder below the project.
- **FR-005**: A component's name MUST be the common folder of its files, made more specific while one subfolder
  holds more than half of them. Duplicate names get ` · N` as today.
- **FR-006**: Links, cycles and the answer's fields MUST be computed as today; the answer format does not change.
- **FR-007**: The web UI's "Hide tests" MUST use the rule of FR-002.
- **FR-008**: Hand-written `components` answers in `fixtures/repos/*/queries.json` change only where FR-001–FR-005
  change them, by hand.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On Graphora itself no component holds both test and non-test files, and no component holds files of
  two projects.
- **SC-002**: On Graphora itself the backend's code components have distinct folder names (none is the bare
  `backend` unless its files really are spread over `backend`).
- **SC-003**: All golden and unit tests pass; `components` on the 5,000-file performance graph stays within its
  existing time limit.
- **SC-004**: Asking twice gives identical answers.

## Assumptions

- Component grouping is feature 019's query (Anna's area); the format does not change, so no schema bump.
- Projects are read from file names in the snapshot, so stored analyses need not be made again.
