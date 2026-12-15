# Live demo — 6 minutes

Goal: start from an unfamiliar repository and end with an evidence-backed architectural answer.

## Before the talk (10 minutes earlier)

```
open -a Docker && make db                      # PostgreSQL
ollama serve                                   # if it is not running; model: qwen3:4b or qwen3:8b
make web-build
export GRAPHORA_DATABASE_URL=postgresql://graphora:graphora@127.0.0.1:5432/graphora
cd backend
uv run graphora analyze <a local git checkout of the demo repository> --store    # pre-analyze: keeps the demo fast
uv run graphora serve --model ollama:qwen3:4b                                    # http://127.0.0.1:8000
```

Open `http://127.0.0.1:8000`, choose the snapshot once, and ask the demo question once beforehand so it is in
"Earlier answers" (the backup for step 6). Use a local git checkout, not a ZIP: hotspots need history.

## Script

| # | Time | Screen | Do | Say |
|---|---|---|---|---|
| 1 | 0:00 | Import | Show the form and "Already analyzed". Point at "Execution: never". | "We give Graphora a repository pinned to one commit. It never runs the code and uses no model here. The same commit always gives the same graph." |
| 2 | 0:40 | Dependency graph, system level | Hover components, open one with a double click. | "472 files become a few dozen components that follow the folders. Solid lines are imports written in code; dashed ones are only likely." |
| 3 | 1:30 | Graph → select a key file | Search `queries.py`, select it, switch on **Impact mode**. | "What breaks if I change this file? 113 files — and for each one, the chain of imports that proves it. 33 of them are only *likely*, and we say so." |
| 4 | 2:20 | Code & evidence | Click "Open code", click an import line. | "Every link has provenance: file, line, commit, extractor version, a hash of the line." |
| 5 | 3:00 | Change impact | Press "Try with the most depended-on files". | "A pull request changes several files. One question: affected files, the evidence, and the tests to run. This is also an MCP tool." |
| 6 | 3:40 | Ask agents | Ask "What breaks if I change backend/src/graphora/verify/claims.py?" (or open the earlier answer). Open **Evidence** on a fact. | "Explorer and Analyst are the model. The Reviewer is plain code: it checks each claim against the graph. Verified facts carry file:line; what cannot be proven is a hypothesis with the reason." |
| 7 | 4:40 | Agent trace | Show tool calls, verdicts, budget. | "Nothing is hidden: every tool call and every verdict." |
| 8 | 5:10 | Hotspots / Cycles | Show the top risk and one cycle with its cut. | "Churn times dependents; and loops with the smallest set of imports to remove." |
| 9 | 5:40 | MCP for agents | Show the snippet and the tool list. | "We do not compete with coding agents — we give them the map. In our benchmark the same model answered dependency questions better and faster with it." |

## Backup plan

- **Model slow or Ollama down**: use the answer in "Earlier answers" and its trace (stored in the browser).
  Steps 1–5 and 8–9 need no model.
- **Database down**: `uv run graphora query graph.json impact <path>` and `change-impact` in a terminal show the
  same facts from a graph file; screenshots are in `presentation/screenshots/`.
- **No network**: nothing in the demo needs the internet if the repository is pre-analyzed.
