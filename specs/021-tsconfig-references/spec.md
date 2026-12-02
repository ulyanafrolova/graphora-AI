# Feature Specification: TypeScript Project References

**Feature Branch**: `021-tsconfig-references`

**Created**: 2026-12-02

**Status**: Draft

**Input**: User description: issue #45. A Vite project keeps its compiler options, including the `@/*` path alias,
in `tsconfig.app.json`. Its `tsconfig.json` has `"files": []` and only lists that file in `references`. Graphora
reads only `tsconfig.json`/`jsconfig.json` and does not follow `references`, so every `@/…` import is unresolved.
On Graphora's own `frontend/` that is 254 unresolved imports, against 116 internal links.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Aliases of a referenced config resolve (Priority: P1)

A developer analyzes a Vite + TypeScript project. `src/graph/GraphView.tsx` has
`import { Answer } from "@/api/types"`. After this feature the import links to `src/api/types.ts`, because
`tsconfig.app.json` declares `"paths": { "@/*": ["./src/*"] }` and covers `src` with its `include`.

**Why this priority**: This is the default layout of every new Vite project. Without it, a React frontend shows
as unconnected files.

**Independent Test**: The new `ts-vite-references` fixture matches its hand-written `expected.json`; Graphora's
`frontend/` gains internal links.

**Acceptance Scenarios**:

1. **Given** a root `tsconfig.json` with `"files": []` and `references` to `./tsconfig.app.json` and
   `./tsconfig.node.json`, and `tsconfig.app.json` with `paths @/*` and `include: ["src"]`, **When**
   `src/main.ts` imports `@/util`, **Then** the edge goes to `src/util.ts` with confidence `resolved`.
2. **Given** the same project, **When** `vite.config.ts` (covered only by `tsconfig.node.json`, which has no
   alias) imports `@/util`, **Then** it stays unresolved, as `tsc` would report.
3. **Given** a reference names a folder (`{ "path": "./packages/ui" }`), **When** resolved, **Then** that folder's
   `tsconfig.json` is the referenced config.
4. **Given** a file covered by no referenced config, **When** resolved, **Then** the root config's own options
   apply, as today.

### Edge Cases

- A referenced config that is missing, leaves the analyzed folder, or cannot be parsed: it is skipped. A broken
  one is reported with the existing warning and the `parse_error` flag.
- Two referenced configs both cover a file: the first in `references` order wins.
- `include` patterns: a folder name (`src`), `**` and `*` wildcards, `?`; `files` entries match exactly;
  `exclude` removes matches. With neither `files` nor `include`, everything below the config's folder is included.
  `exclude` defaults to `node_modules`, `bower_components` and `jspm_packages`.
- `extends` inside a referenced config keeps working for `baseUrl` and `paths`.
- Never run `tsc` or Node; config files are data.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: When the nearest `tsconfig.json`/`jsconfig.json` of a file has `references`, each entry's `path`
  MUST be read as data. A file path is the config itself; a folder path means its `tsconfig.json`. Entries
  outside the analyzed folder or not walked are ignored.
- **FR-002**: The options of the first referenced config whose `files`/`include` minus `exclude` covers the file
  MUST apply to it. Patterns are relative to that config's folder.
- **FR-003**: When no referenced config covers the file, the nearest config's own options MUST apply, as today.
- **FR-004**: Referenced configs that cannot be parsed MUST be reported like other broken configs.
- **FR-005**: The JS resolver version MUST change, so stored analyses are made again.
- **FR-006**: A new hand-written golden fixture `ts-vite-references` MUST cover FR-001–FR-003.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On Graphora's `frontend/`, the `@/…` imports of `src/` and `tests/unit` resolve. Unresolved imports
  drop from 254 to only those without a target.
- **SC-002**: All existing golden fixtures are unchanged.
- **SC-003**: Analyzing twice gives a byte-identical graph.

## Assumptions

- The TS/JS resolver is Ulyana's area (003); the PR needs her review.
- `references` of referenced configs (deeper build graphs) are not followed.
- `include`/`files`/`exclude` inherited through `extends` are not followed; only the config's own lists count.
