# Quality review — 2026-12-15

## How it was reviewed

- **Automated**: backend `pytest`, `ruff`; frontend ESLint, `tsc -b`, Vitest; Playwright end-to-end against the
  test server (results in `FINAL_REPORT.md`).
- **By eye**: every screen was opened in a real browser on a 472-file snapshot (Graphora itself, with git history)
  and screenshotted before and after (`frontend/scripts/shots.mjs`; after: `presentation/screenshots/`).
- **Independent review**: one separate reviewer agent read the whole diff without running anything, with five
  responsibilities: backend correctness, frontend, security, benchmark fairness, missing tests. One agent, not
  six in parallel, to keep the laptop cool while the benchmark was running. Its findings were treated as
  suggestions; each was checked against the code before a change.

## Findings and what was done

| # | Area | Finding | Severity | Outcome |
|---|---|---|---|---|
| 1 | API | A deeply nested JSON body raised `RecursionError` → 500 instead of 400 | low | fixed |
| 2 | Query | `cut` when `max_depth` is not given | low | checked: same as `impact` (`False`), no change |
| 3 | Change impact UI | "Only likely" and "By component" were computed from the shown items while the note said totals count all | medium | fixed: limit raised to 500, both labelled "of the N shown" when cut |
| 4 | Change impact UI | Pasting only paths that are not in the graph still said "nothing depends on the changed files" | medium | fixed: says that no given path is in the graph; test added |
| 5 | Change impact UI | `a/` and `b/` prefixes were stripped from every line, so a real folder `a/` was renamed | medium | fixed: stripped only on diff header lines; test added |
| 6 | Agents UI | Every verified claim said "the file, the line and the link exist", also for claims where no link is checked | low-medium | fixed: wording per claim kind |
| 7 | Cycles UI | "Smallest set of imports" although large groups use a greedy cut | low | fixed: wording says which |
| 8 | Accessibility | Term explanations are `title` tooltips: nothing on keyboard focus or touch; `aria-label` replaced heading text | low | fixed: the explanation is a real tooltip that opens on hover, keyboard focus and tap (`aria-describedby`) |
| 9 | Import UI | Duplicate React keys for identical warnings | low | fixed |
| 10 | Benchmark | grep tool followed in-repository symlinks pointing outside | low | fixed |
| 11 | Benchmark | A model-supplied regular expression has no timeout | low | open (documented) |
| 12 | Benchmark | A bad tool argument killed a grep run but was recoverable for MCP — unfair to grep | medium | fixed for later runs; the recorded runs were checked for this error (see the benchmark report) |
| 13 | Benchmark | Ground truth shares Graphora's convention about parent `__init__.py`; README overstated independence | medium | wording fixed, limit stated |
| 14 | Benchmark | All questions are structural; none where grep is naturally strong | medium | stated as scope in README and report |
| 15 | Benchmark | A run without an answer scored 1.0 on a question with an empty expected set (latent) | medium | fixed |
| 16 | Benchmark | "yes, because…" parsed as no answer | low | fixed |
| 17 | Benchmark | Runs of two models would merge in one file | low | documented: one model per file |
| 19 | Benchmark | The 4,000-character cap cuts Graphora's long answers on two questions | low | stated as a limit |

Checked and found fine by the reviewer: determinism of the multi-source search (everything sorted), no empty
`min()`, non-file targets do not crash, HTTP validation (bool-as-int, unknown fields, body cap, error shape),
CLI behaviour of the other questions, no `dangerouslySetInnerHTML`, links built through `toPath`, hypothesis
citations deliberately not linked, path traversal in the benchmark tools, equal prompt and budgets for both groups.

## Tests still missing (not written in this session)

Written after the review (commit `c6722a8`): HTTP body validation (invalid and too deeply nested JSON, oversized
body, bool `limit` and `max_depth`, non-bool `include_type_only`, a query parameter on the POST), a dependent inside
a cycle, exactly 500 paths, and the benchmark's `score.parse` and `score.score`. Still missing:

- `change_impact` with `ext:` / asset targets.
- Unit tests for the benchmark's `truth.imports` (it is checked as a whole against Graphora: 0 differences).
- UI: Evidence wording for `query` and `definition` claims.

## Product review (own, as a first-time user)

- **Value shown**: impact with a proof chain, verified vs. hypothesis in agent answers, and Change impact are the
  three places where Graphora does something a chat assistant does not. The demo script leads with them.
- **Still weak**: the file level of a large graph is a hairball (the component level is the readable one); a first answer from a small local model takes a minute or more; the agents cannot yet
  use `change_impact`.
