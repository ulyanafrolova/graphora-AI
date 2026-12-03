# Tasks: Components that Follow the Project's Folders

- [X] T001 [US1] Unit tests: folders above 40 opened, small subfolders join the folder's own files, folders of 40
  or fewer kept whole, flat big folders split by communities, deterministic (`backend/tests/unit/test_components.py`)
- [X] T002 [US1] Folder walk `_folder_groups` in `components()` (`backend/src/graphora/graph/queries.py`)
- [X] T003 [US1] Golden `components` answers by hand where they change; contract text in
  `specs/019-frontend/contracts/backend.md`
- [ ] T004 [P] [US2] `componentLabels` shortest unique suffix, with Vitest (`frontend/src/graph/names.ts`)
- [ ] T005 [US3] Component panel: subfolders, depends-on and used-by lists, link hover count
  (`frontend/src/graph/ComponentPanel.tsx`, `elements.ts`, `style.ts`)
- [ ] T006 [US4] Subfolder boxes at the Component level (`frontend/src/graph/elements.ts`, `cy.ts`, `style.ts`)
- [ ] T007 Full suites, e2e; measure on `backend-develop` and Graphora; PR
