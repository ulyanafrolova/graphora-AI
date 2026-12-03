# Implementation Plan: Components that Mean Something

**Branch**: `022-components` | **Date**: 2026-12-02 | **Spec**: [spec.md](spec.md)

## Summary

`components()` in `graph/queries.py` partitions files before grouping:
1. it finds projects from marker file names in the snapshot's coverage;
2. it splits each project's test files into one tests component;
3. it runs Louvain per project on the remaining files;
4. it keeps unlinked files inside their project.

Names descend from the common folder into a subfolder that holds a majority of the files. The answer format is
unchanged. The web UI's `isTest` gets the same rule.

## Technical Context

- **Language**: Python 3.12, NetworkX Louvain (seed 0), TypeScript for the UI rule.
- **Testing**: `tests/unit/test_components.py`, golden `queries.json`, Vitest `graph-elements.test.ts`.
- **Performance**: per-project Louvain is no slower than one run over the whole graph; covered by the existing
  performance test.

## Constitution Check

| Principle | Check |
|---|---|
| II. Deterministic | Pass. Projects, partitions and names are sorted; Louvain keeps seed 0. |
| IV. Honest confidence | Pass. Grouping is a view; no edge changes. |
| VII. One query layer | Pass. All in `graph/queries.py`; the UI only reuses the test rule for hiding. |
| VIII. Golden tests | Pass. Hand-written `queries.json` answers updated by hand where names change. |

## Source Code

```text
backend/src/graphora/graph/queries.py      _projects, _is_test, _base_name (majority folder), components()
backend/tests/unit/test_components.py      tests apart, projects apart, names
fixtures/repos/*/queries.json               components answers where they change
frontend/src/graph/elements.ts             isTest: same rule as FR-002
frontend/tests/unit/graph-elements.test.ts
specs/019-frontend/contracts/backend.md     how components are made
```
