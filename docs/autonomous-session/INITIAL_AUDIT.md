# Initial audit — 2026-12-15

State of the repository at the start of the autonomous session, established from the code, git and a running
instance — not from the documentation.

## Repository state

- `main` is at `9086cfd` (merge of PR #43). Features 001–022 are merged: analysis of Python, TS/JS and C#,
  queries, store and HTTP API, MCP server, pipeline jobs, claim verifier, agents, ask over SSE, hotspots, HTTP
  bridge, HTTP queries, web UI, Python source roots, tsconfig references, components.
- `demo-all` holds PR #51 (*023 module components*: components follow folders) which is **not in `main`**. The
  local checkout was on that branch, so this is the UI the team looks at.
- PR #53 `023-semantic-search` is **open** against `main` (search package, numpy, new store tables). Not reviewed,
  so it is not included in this work.
- The README "Status" section was stale: it listed 001–006 as done and 007–009 as in progress.
- Working branch of the session: `claude/autonomous-ux-benchmark`, a separate git worktree, based on `main` with
  `demo-all` merged in (one trivial test conflict).

## Baseline tests (before any change)

| Suite | Result |
|---|---|
| Backend `pytest -m "not db and not slow"` | 2331 passed, 2 skipped |
| Frontend ESLint, `tsc -b` | clean |
| Frontend Vitest | 131 passed |

## What works (checked in the running app)

Import form and job progress, system → component → file graph, impact mode, code view with edge provenance,
cycles with a suggested cut, hotspots (needs git history), ask with a live trace, trace page, MCP page with
copyable snippets, snapshot picker.

## Problems found

| # | Area | Problem | Priority |
|---|---|---|---|
| 1 | Navigation | "PR impact" and "Security" open a page that only says "not available" — dead ends that look like features | P1 |
| 2 | Agents | The answer card always showed "Reviewer ✓ verified", even with zero verified facts or with hypotheses | P0 (misleading) |
| 3 | Agents | A claim showed no evidence beyond one `file:line`: not the claim as made, not why a hypothesis failed | P1 |
| 4 | Agents | Empty Ask page explained nothing about the three roles or what "verified" means | P1 |
| 5 | Cycles | Three fixed columns overflowed the page at 1440 px: "Edge to remove" was cut off | P1 (layout bug) |
| 6 | Import | A fresh browser saw only the form: stored analyses were reachable only through the small header picker | P1 |
| 7 | Import | No URL validation hint, no summary of the result, reuse of a stored analysis was invisible | P2 |
| 8 | Terms | provenance, heuristic, unresolved, hotspot, bus factor, component were never explained in the UI | P1 |
| 9 | Hotspots | The formula was one line; "Bus factor" column showed the author count without saying so; no score column | P2 |
| 10 | Graph | Unresolved imports of a selected file were not shown; impact mode listed components but not the files | P2 |
| 11 | Impact | No way to ask about several changed files at once (a pull request) in CLI, API, MCP or UI | P1 |
| 12 | MCP | The `components` tool description still said "Louvain" after 023 made components follow folders | P3 |
| 13 | Docs | README status and architecture diagram were behind the code; no MCP setup guide | P1 |
| 14 | History | A git worktree is treated as "no git" (deliberate: only a self-contained `.git` folder is read) — hotspots are empty there | noted, by design |
| 15 | Environment | Only `qwen3:4b` is installed locally; the documented default `qwen3:8b` is not | noted |

## Technical risks

- Small local models think for a long time before answering (minutes per question with `qwen3:4b`).
- The file-level graph of ~500 files is a dense hairball; the component level is the readable one.
- `PR impact` as originally imagined (diff of two snapshots, reading a PR from GitHub) is larger than one session.

## Plan

1. P0/P1: honest agent verdicts and evidence; a real "Change impact" feature end to end; guide and glossary;
   cycles layout; import page; planned-Security page.
2. Benchmark grep vs. Graphora MCP with an independent ground truth.
3. Independent reviews, fixes.
4. Presentation, defense Q&A, README and MCP guide.
