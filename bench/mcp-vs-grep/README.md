# Benchmark: grep-based exploration vs. Graphora MCP

**Question.** Does giving an AI agent Graphora's dependency graph improve its answers about repository
architecture, compared with exploring the repository with grep and file reads?

## Design

| | Group A — `grep` | Group B — `graphora` |
|---|---|---|
| Model | the same, one setting (`--model`, default `ollama:qwen3:4b`) | the same |
| Model options | Graphora's own: temperature 0, `num_ctx` 16384 | the same |
| Tools | `grep` (regular expression over file contents), `list_files`, `read_file` | the tools of the real `graphora mcp --graph` server, over stdio |
| Sees | the files of the commit | the graph of the same commit; no file contents |
| Budget | 12 tool calls, 300 s, 4,000 characters per tool result | the same |
| Prompt | one system prompt and answer format (`ANSWER: [...]`), one sentence names the tool kind | the same |

Group B gets nothing but the MCP tools: no hints, no pre-computed answers. Group A gets nothing from Graphora.

**Repository.** Graphora's own backend package, `backend/src` of
`github.com/ulyanafrolova/graphora-AI` at commit `9086cfd4742e2d41fd8a9e44cdbcd7334c5d21b8` (78 Python files,
237 import links between them).

**Questions.** 12, in `questions.json`: direct dependents (2), direct dependencies (2), transitive impact (3),
cycles (1), definitions (2), reachability yes/no (2). Every answer is a set of files or yes/no, so it is scored by
code. Questions about judgement ("is this good design?") are deliberately left out: they cannot be scored
objectively.

**Ground truth** is computed *without Graphora*: `truth.py` reads every import with Python's `ast` module and
resolves module names to files. `truth.py --check` then compares that with Graphora's graph link by link. Result
for this commit: 78 files, 237 links, **0 differences**. So the expected answers are not read from the tool under
test, and the check is also an independent validation of Graphora's Python analysis.

Stated limits of this design:

- **Scope.** All six kinds of question are structural (who imports what), which is what Graphora is built for.
  There are no questions about what code *does*, where reading files is the right tool. The result says nothing
  about those.
- **One convention.** "A imports B" means the file that defines the imported module or name. A parent
  `__init__.py` that Python also executes on `from pkg import sub` is not counted. `truth.py` and Graphora share
  this convention, so an answer that names such an `__init__.py` is scored as wrong.
- **Output cap.** The 4,000-character cap also cuts Graphora's long answers (q05, q07: 30+ files with chains), so
  those two questions partly measure the cap; the model may page with `limit`.
- **Model.** `raw.jsonl` is appended to; keep one model per file.

**Metrics** (`score.py`, fixed before the runs): exact match, precision, recall and F1 over the named files;
unsupported claims = named files that are not in the truth, split into `wrong` (existing file) and `invented`
(no such file); runs without an answer; tool calls, seconds, input and output tokens (as reported by Ollama).

## Reproduce

```
cd <repository>
mkdir -p bench/mcp-vs-grep/work/repo
git archive 9086cfd4742e2d41fd8a9e44cdbcd7334c5d21b8 backend/src | tar -x -C bench/mcp-vs-grep/work/repo
cd backend
uv run graphora analyze ../bench/mcp-vs-grep/work/repo/backend/src --no-history --out ../bench/mcp-vs-grep/work/graph.json
uv run python ../bench/mcp-vs-grep/truth.py ../bench/mcp-vs-grep/work/repo/backend/src --check ../bench/mcp-vs-grep/work/graph.json
ollama pull qwen3:4b                                   # Ollama runs natively
uv run python ../bench/mcp-vs-grep/run.py --model ollama:qwen3:4b --pause 10
uv run python ../bench/mcp-vs-grep/score.py            # results/scores.json, results/summary.md
```

`run.py` runs one model call at a time and sleeps between runs (`--pause`), so a laptop stays cool.
`--only q01,q05` and `--trials N` repeat chosen questions.

## Files

- `questions.json` — questions with the expected answers written by `truth.py --write`.
- `truth.py`, `run.py`, `score.py` — ground truth, runner, scoring.
- `results/raw.jsonl` — every run: answer, tool calls with arguments, tokens, seconds.
- `results/scores.json`, `results/summary.md` — per-run scores and the aggregated tables.

Results and their limits are discussed in `docs/autonomous-session/BENCHMARK_REPORT.md`.
