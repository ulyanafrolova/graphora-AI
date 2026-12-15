# 024 — Change impact (PR impact, first slice)

**Status**: implemented in the autonomous session of 2026-12-15 (see `docs/autonomous-session/`).
Written after the fact as a short spec; no plan/tasks artifacts.

## Why

"PR impact" was a navigation item without a screen. The graph already answers `impact` for one file; a pull request
changes several files, and a reviewer wants one answer: *what can this change break, and which tests cover it?*

## What

One new graph question, `change_impact`, answered by code in `graph/queries.py` and exposed everywhere the other
questions are:

| Surface | Form |
|---|---|
| CLI | `graphora query graph.json change-impact <path> [<path> …] [--max-depth N] [--limit N] [--no-type-only]` |
| HTTP | `POST /api/v1/change_impact` with `{"repository", "snapshot", "targets": [...], "max_depth"?, "include_type_only"?, "limit"?}` |
| MCP | tool `change_impact(targets, max_depth?, include_type_only?, limit?)` |
| Web UI | screen "Change impact": paste the changed paths (for example the output of `git diff --name-only`) |

### Requirements

- **FR-001** The answer lists every file that depends, directly or through other files, on at least one changed
  file; nearest first, then by path. A changed file is never listed as affected.
- **FR-002** Each item carries its distance to the nearest changed file and one chain of import links to it; every
  link cites `file:line` and keeps its confidence. An item reached through a heuristic link is `heuristic`.
- **FR-003** A path that has no node (deleted file, documentation, skipped folder, invalid path) does not fail the
  answer: it is listed in `not_in_graph` with the reason. At least one path must be given; at most 500.
- **FR-004** `tests` lists the test files (the rule of 022, `_is_test`) among the changed and affected files — all
  of them, whatever `limit` — as "tests to run".
- **FR-005** The answer is deterministic: duplicates and the order of the given paths do not change its bytes.
- **FR-006** With one changed file the items equal those of `impact` for that file.
- **FR-007** HTTP uses POST because a change may name more paths than an address can hold; the handler still only
  reads the store.

### Not in this slice

- Reading a pull request or a diff from GitHub; comparing the graphs of two snapshots (architecture diff).
- `follow_barrels` and `level="project"` (use `impact` per file or project for those).
- Agents do not get this tool yet; the verifier has no `change_impact` claim.

## Tests

`backend/tests/unit/test_change_impact.py`, plus cases in `test_mcp_tools.py`, `test_query_cli.py`,
`test_http_queries_api.py`, `test_ui_api.py`; frontend `tests/unit/change-impact.test.tsx`.
