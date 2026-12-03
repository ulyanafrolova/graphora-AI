# Feature Specification: Components that Follow the Project's Folders

**Feature Branch**: `023-module-components`

**Created**: 2026-12-03

**Status**: Draft

**Input**: On a real NestJS backend (`backend-develop`, 403 files) the System level shows 18 components: six are
named `dto`, two `modules · 2/3`, one `src`, and there is no `billing` although `src/modules/billing` exists. The
communities cut across modules by import density, and the UI shows only the last folder of a name. The user knows
the project as `src/modules/<module>` and `src/shared/<area>` and wants the System level to show those parts, with
more information on each, while keeping the two levels of the mockup (System → Component).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - The System level shows the project's modules (Priority: P1)

A developer opens a stored snapshot of a NestJS backend. The System level shows one component per module
(`billing`, `orders`, `payments`, `menu`, …), one per area of `src/shared` (`ai`, `auth`, `http`, …), and `infra`,
`scripts`, the root files and the tests. A module's DTOs are inside the module's component.

**Why this priority**: This is the map the user knows. Without it the System level is a puzzle of `dto` circles.

**Independent Test**: Unit tests over small graphs, the golden `components` answers, and the component names on
`backend-develop` and on Graphora itself.

**Acceptance Scenarios**:

1. **Given** a folder with more than 40 code files, **When** components are made, **Then** it is opened into its
   subfolders, each a component (opened again while still above 40), and its own files form a component named by
   the folder.
2. **Given** a subfolder with fewer than 5 code files in an opened folder (3 at the top of the analyzed folder), **Then** its files join the folder's own
   files instead of making a tiny component.
3. **Given** a folder of 40 or fewer code files, **Then** it is one component, however its files import each other.
4. **Given** a folder with no subfolders to open, **Then** it is one component up to 150 code files; above that it
   is split into communities (Louvain, fixed seed) of at least 5 files, the rest in one more, named by the folder
   with ` · N`.
5. **Given** the same snapshot twice, **Then** the answer is byte-identical.

### User Story 2 - Names that say which part it is (Priority: P1)

Two components called `auth` (`src/modules/auth` and `src/shared/auth`) read `modules/auth` and `shared/auth` on the
graph; a component whose name is unique reads only its last folder (`billing`).

**Independent Test**: Vitest over `componentLabels`.

**Acceptance Scenarios**:

1. **Given** names `src/modules/auth` and `src/shared/auth`, **Then** the labels are `modules/auth` and
   `shared/auth`.
2. **Given** `src/modules/billing` and no other `billing`, **Then** the label is `billing`.

### User Story 3 - More information on a component (Priority: P2)

Selecting a component shows what it is made of (`api 6 · application 9 · infrastructure 4`) and lists the
components it depends on and those that use it, each with its number of imports and clickable. Hovering a link
between two components shows its number of imports.

**Independent Test**: Vitest over the panel's lists and an e2e check of the panel.

### User Story 4 - Inside a component, files grouped by subfolder (Priority: P2)

Opening `billing` shows its files in boxes `api`, `application`, `infrastructure` (the subfolders of the
component's folder), so the layers of a module can be seen at once.

**Independent Test**: Vitest over the elements of the Component level; e2e that an open component draws its
subfolder boxes.

### Edge Cases

- A project marked by a project file (022 FR-001) is opened the same way starting at its folder; components never
  span two projects.
- Test files keep their own component per project (022 FR-003).
- A folder whose only content is one subfolder is passed through: the name is the deeper folder.
- A component with files in one folder only draws no boxes.
- The root folder's own files are named `.` (shown as `(root)`).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Inside each project (022 FR-001), non-test files MUST be grouped by folders: a folder with more than
  40 non-test files is opened into its subfolders; otherwise it is one component. This replaces 022 FR-004 and
  FR-005 for folders that have subfolders.
- **FR-002**: In an opened folder, subfolders with fewer than 5 non-test files (3 at the top of the analyzed
  folder, which is always opened) and the folder's own files MUST form
  one component named by the folder (`.` at the top).
- **FR-003**: A folder with no subfolder big enough to open MUST be one component up to 150 non-test files; above
  that it MUST be split by communities (Louvain, fixed seed); communities below 5 files and unlinked files form one
  more component. Its components are named by the folder.
- **FR-004**: A component's name MUST be its folder path; duplicates get ` · N` as today.
- **FR-005**: Links, cycles, tests components and the answer's fields MUST be computed as today; the answer format
  does not change.
- **FR-006**: The web UI MUST label a component with its last folder that says something, and with as many folders
  before it as needed to tell two components apart.
- **FR-007**: The component panel MUST show the component's subfolders with their file counts, and the components it
  depends on and that use it with import counts; links between components MUST show their import count on hover.
- **FR-008**: The Component level MUST draw the open component's files grouped in boxes by subfolder when they lie in
  two or more subfolders.
- **FR-009**: Hand-written `components` answers in `fixtures/repos/*/queries.json` change only where FR-001–FR-004
  change them, by hand.

## Success Criteria *(mandatory)*

- **SC-001**: On `backend-develop` every folder of `src/modules` with 3 or more files is a component of its own, and
  no component is named `dto`.
- **SC-002**: On Graphora, `backend/src/graphora/<package>` and `frontend/src/<area>` are components.
- **SC-003**: Components are made within the time of the existing large-graph test (5,000 files).

## Assumptions

- 40, 150, 5 and 3 are fixed in this version; they fit a screen of components (about 20–40) on both test projects.
- Subfolder counts in the panel come from the file paths of the component in the answer: a view of the answer, not
  a graph fact.
