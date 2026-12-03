# Tasks: Components that Mean Something

- [X] T001 [US1] Unit tests: test files split into one component per project, named `<project>/tests` or their
  common folder; linked to code (`backend/tests/unit/test_components.py`)
- [X] T002 [US2] Unit tests: projects never share a component; unlinked files keyed by project
- [X] T003 [US3] Unit tests: majority-folder names, even spread keeps the common folder, duplicates get ` · N`
- [X] T004 `_projects`, `_is_test`, per-project Louvain, tests components in `components()`
  (`backend/src/graphora/graph/queries.py`)
- [X] T005 Majority-folder `_base_name`
- [X] T006 Golden `queries.json` components answers by hand where they change; contract text in
  `specs/019-frontend/contracts/backend.md`
- [X] T007 [P] UI `isTest` with the same rule (`frontend/src/graph/elements.ts`) and its Vitest case
- [X] T008 Full suites; measure on Graphora (component names, no mixed components); PR
