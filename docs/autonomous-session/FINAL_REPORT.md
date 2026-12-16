# Final report — autonomous session, 2026-12-15 → 2026-12-16

## 1. Executive summary

In one session Graphora got a new end-to-end feature (**Change impact**: what a set of changed files can break and
which tests to run — in the CLI, the HTTP API, the MCP server and the web UI), an interface that explains itself
and no longer overstates what the agents verified, a reproducible **benchmark** of the same model with grep tools
and with Graphora MCP (8 of 12 exact answers against 4 of 12, with the limits stated), and a complete set of
**defense materials** (16 slides, speaker notes, a 6-minute demo script, 18 prepared answers). All work is on the
branch `claude/autonomous-ux-benchmark`; nothing was committed to `main`, nothing was merged or force-pushed.

## 2. Initial state

- `main` at `9086cfd`; the team's newest UI work (module components, PR #51) on `demo-all`, not yet in `main`;
  PR #53 (semantic search) open.
- Backend: 2331 tests passed, 2 skipped (without the database); frontend: lint and types clean, 131 unit tests.
- The product worked: analysis of Python, TypeScript/JavaScript and C#, the store, the HTTP API, agents, MCP, UI.
- Details: `docs/autonomous-session/INITIAL_AUDIT.md`.

## 3. Main discoveries

1. **The agent answer card said "verified" for every answer**, also when claims were rejected. The most serious
   honesty problem in the UI.
2. **"PR impact" and "Security" were empty placeholders** in the navigation; MCP showed a hand-written terminal
   that looked like real output.
3. **No screen explained itself**: confidence levels, hotspots' formula, why a cycle matters, what the agents do.
4. The Cycles screen overflowed: the third column left the page on a laptop screen.
5. The README said agents and MCP were "planned" although both were built.
6. The documented default model `qwen3:8b` was not installed on this machine, only `qwen3:4b`. With it, a live
   question took about 6 minutes and ended with "Nothing about the question could be verified" — honest, but not
   usable for a live demo (see the demo script's backup plan).
7. A graph analyzed from a git *worktree* has no history ("no git"). This is a deliberate safety rule of the
   history reader, not a bug.

## 4. Features implemented

| Feature | Where |
|---|---|
| `change_impact` query: affected files of a set of changed files, the chain of imports for each, tests to run, paths without a node listed and not failed | `backend/src/graphora/graph/queries.py`, `results.py`; spec `specs/024-change-impact/spec.md` |
| The same question in the CLI (`graphora query graph.json change-impact a.py b.py`), over HTTP (`POST /api/v1/change_impact`) and as an MCP tool | `cli/__init__.py`, `api/questions.py`, `mcp/server.py` |
| Change impact screen (paste `git diff --name-only` or `git status --short`) | `frontend/src/insights/ChangeImpactPage.tsx` |
| Guide & glossary screen, term tooltips (hover, keyboard, tap) | `frontend/src/shell/GuidePage.tsx`, `Term.tsx` |
| Benchmark harness with independent ground truth | `bench/mcp-vs-grep/` |

## 5. Frontend improvements

- **Agents**: verdict counts instead of a constant "verified"; per-claim *Evidence* with what the verifier checked
  and the real rejection reason in words; hypotheses' citations are not links; empty state explaining the three
  roles; live trace wording; a Stop button.
- **Navigation**: one-line hints, "Change impact" in place of "PR impact", Security labelled *planned* with an
  honest page, a hint when no snapshot is open.
- **Import**: list of already analyzed repositories, URL hint, a result line (files, links, unresolved, reused or
  new), warnings, the steps of an analysis.
- **Graph panels**: unresolved imports of a file, nearest affected files in impact mode, confidence tooltips,
  "Start here" in the overview.
- **Hotspots**: the formula stated, a score column. **Cycles**: layout fixed, why a cycle matters, each link opens
  its import line, "Show on the graph".
- **MCP page**: what MCP is, a setup snippet, the terminal marked as an illustration.

## 6. Backend improvements

- `change_impact` (multi-source backward search; deterministic, sorted; limit 500 changed paths).
- `POST /api/v1/change_impact` with strict validation and the standard error shape; a too deeply nested JSON body
  now gives 400 instead of 500.
- MCP: tool `change_impact`; the stale description of `components` corrected.

## 7. New API endpoints and database changes

- New endpoint: `POST /api/v1/change_impact`, body `{repository, snapshot, targets, max_depth?,
  include_type_only?, limit?}`; the answer equals `graphora query … change-impact --format json`.
- New MCP tool: `change_impact(targets, max_depth?, include_type_only?, limit?)`.
- **No database or schema changes.** The graph schema (`schema/graph.schema.json`) is unchanged.

## 8. Tests run and actual results

All run on 2026-12-16 after the last code change, on the branch head.

| Check | Command | Result |
|---|---|---|
| Backend, all tests incl. database and performance | `uv run pytest` with `GRAPHORA_TEST_DATABASE_URL` | **2843 passed, 2 skipped, 0 failed** (72 s) |
| Benchmark scripts | `uv run pytest ../bench/mcp-vs-grep/tests` | 3 passed |
| Backend lint | `uv run ruff check src tests ../bench` | clean |
| Frontend lint and types | `npx eslint .`, `tsc -b` | clean |
| Frontend unit tests | `npm test` (Vitest) | **137 passed** (21 files) |
| Frontend build | `npm run build` | ok |
| End to end | `npx playwright test` (Chromium, real server and database) | **24 passed** |
| Ground truth against Graphora | `truth.py --check` | 78 files, 237 links, 0 differences |

Not run: the live-model tests (`pytest -m llm`, skipped without `GRAPHORA_TEST_MODEL`) — these are the 2 skipped.
An earlier full run showed 2 failures: one was a test listing the API's endpoints that did not know the new POST
(test updated), the other failed only because my demo server was holding the work folder (passes once stopped).

By hand: every screen opened in a browser on a 472-file snapshot, before and after; one live question to the
agents with `qwen3:4b` (about 6 minutes, no verifiable statement — see section 3).

## 9. Review findings and fixes

One independent, read-only reviewer agent (backend, frontend, security, benchmark fairness, tests) plus my own
screen-by-screen check. 19 findings: 4 medium UI/benchmark issues and 10 lower ones fixed, 1 checked and needing
no change, 1 left open (no timeout on a model-supplied regular expression in the benchmark's grep tool), the rest
documented as limits. Full table: `docs/autonomous-session/QUALITY_REVIEW.md`.

The mission asked for six separate reviewers. I used one agent wearing five hats and reviewed UX and product
myself, because the user asked during the session to keep the laptop cool and not to run many agents in parallel.

## 10. Benchmark results and limitations

Same model (`qwen3:4b`, local), same prompt and budgets, 12 structural questions about Graphora's own backend at
commit `9086cfd`; ground truth computed with Python's `ast`, independent of Graphora (237 links, 0 differences).

| | grep tools | Graphora MCP |
|---|---:|---:|
| Exact answers | 4 / 12 | 8 / 12 |
| Mean F1 | 0.45 | 0.74 |
| Files named outside the expected answer | 5 (all invented) | 0 |
| Runs without an answer (time limit) | 5 | 3 |
| Mean tool calls | 2.9 | 1.7 |
| Mean seconds per question | 334 | 199 |
| Mean input / output tokens | 5,028 / 4,675 | 5,383 / 2,780 |

Where Graphora did not help: the two largest impact questions (both groups 0, out of time), one dependencies
question (grep 0.46, Graphora 0), and input tokens (about equal). Limits: one repository, one small model, one
trial per question, structural questions only, questions written by the tool's authors. Full report:
`docs/autonomous-session/BENCHMARK_REPORT.md`; raw runs: `bench/mcp-vs-grep/results/`.

## 11. Presentation materials

| File | What |
|---|---|
| `presentation/slides.html` | 16 slides, self-contained; open in a browser, ← → to move, print to PDF |
| `presentation/build_slides.py` | regenerates the slides and notes; benchmark numbers are read from the results |
| `presentation/SPEAKER_NOTES.md` | notes per slide |
| `presentation/DEMO_SCRIPT.md` | 6-minute live demo, setup commands, backup plan |
| `presentation/DEFENSE_QA.md` | 18 hard questions with answers |
| `presentation/screenshots/` | 14 real screenshots of the application |

## 12. Commits

On top of the merge of `demo-all` (`54d9024`), oldest first:

| Hash | Commit |
|---|---|
| `729134e` | graph: change_impact — what a set of changed files can break, in CLI, HTTP and MCP (024) |
| `25ef434` | ui: Change impact screen, guide and glossary, evidence per claim, honest verdict counts, explained hotspots and cycles, analyzed list on import |
| `053f020` | bench, docs: grep vs Graphora MCP benchmark with independent ground truth; MCP guide; README status in step with the code |
| `c0a119c` | review fixes: change impact never claims beyond what was computed, diff prefixes, reviewer wording per claim kind; benchmark scoring and tool errors; defense Q&A and demo script |
| `71ed7f6` | presentation: slides generated from benchmark data, speaker notes, screenshots; quality review |
| `3eaa07e` | docs: worklog of the session |
| `c6722a8` | tests: change impact in cycles and at the path limit, HTTP body validation, benchmark scoring |
| `de1cf4e` | ui: glossary terms open on hover, keyboard focus and tap; review notes updated |
| `9f71378` | readme: real screenshots of the application in place of concept mockups |
| `ef032f9` | bench: results of the run, report; slides, defense answers and demo script with the measured numbers; endpoint list test |
| `b58eb25` | ui: earlier answers and other link buttons align left |
| `3ffa8ff` | bench: second trial of three questions kept apart, repeatability in the report; final report draft |

Plus the commit that adds this list and the pull request link.

## 13. Branch and pull request

- Branch: `claude/autonomous-ux-benchmark` (worktree `../graphora-autonomous`), created from `origin/main`, with
  `origin/demo-all` merged in. Pushed without force; `main` untouched.
- Pull request: https://github.com/ulyanafrolova/graphora-AI/pull/54 (to `main`, **not merged** — for human review).

## 14. Status by item

**Completed**
- Reconnaissance and audit (`INITIAL_AUDIT.md`), worklog (`WORKLOG.md`).
- Change impact end to end, with spec, tests and docs.
- UI honesty and explanation work on every screen listed in section 5.
- Benchmark: harness, independent ground truth, one full run, scoring, report.
- Independent review and fixes (`QUALITY_REVIEW.md`).
- Presentation: slides, notes, demo script, defense answers, screenshots.
- README, `CLAUDE.md`, `docs/mcp.md` in step with the code.

**Partially completed**
- *Six reviewers*: one reviewer agent with five hats plus my own UX/product review (machine load).
- *Benchmark size*: 12 questions, one trial each, plus a second trial of three questions; one model, one repository.
- *Accessibility*: term tooltips fixed; no full keyboard or screen-reader audit was done.
- *Security screen*: honest "planned" page, nothing computed.

**Not completed**
- The agents (Explorer, Analyst) cannot call `change_impact`; it would need a new claim kind in the verifier.
- Change impact from two commits (a real diff of snapshots); the screen takes a list of paths.
- A readable file-level layout for large graphs; labels on the hotspots treemap; cancelling a running import.
- Tests for `change_impact` with external or asset targets and for the benchmark's `truth.imports`.

**Blocked**
- A good live agent demo on this machine: only `qwen3:4b` is installed, and it is too weak and slow for it.
  Not downloaded during the session (several gigabytes, user's machine). Fix: `ollama pull qwen3:8b`.

## 15. Remaining issues

- `qwen3:4b` often fails to produce checkable claims; answers take minutes on this laptop.
- The benchmark's grep tool has no timeout for a model-supplied regular expression.
- `truth.py` and Graphora share one convention about parent `__init__.py` files (stated in the benchmark README).
- The branch contains PR #51's commits (merged from `demo-all`); if #51 is merged to `main` first, this PR's diff
  shrinks to the session's own work.

## 16. Recommended next steps

1. Review and merge PR #51, then this pull request; rehearse the demo with `qwen3:8b`.
2. Give the Analyst the `change_impact` tool with a verifiable claim kind.
3. Architecture diff between two snapshots, so Change impact takes a real pull request.
4. Extend the benchmark: 2–3 more repositories (TypeScript, C#), a larger model, 3+ trials, and questions about
   behaviour where grep should win, to show the boundary honestly.
5. Call-level links to narrow "may be affected" and to build the planned Security screen on real paths.

## Decisions taken without asking

See `WORKLOG.md` ("Decisions taken without asking"): base = `main` + `demo-all`; `bench/` instead of
`benchmarks/`; "Change impact" instead of "PR impact"; Security kept as *planned*; `qwen3:4b` as the benchmark
model; slides as generated HTML.

## Services started during the session

Docker Desktop, a PostgreSQL container (compose project of the worktree) and `graphora serve` on port 8000 were
started for testing and stopped at the end; Docker Desktop itself was left running.
