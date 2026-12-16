# Benchmark report — the same model with grep tools and with Graphora MCP

Run on 2026-12-15/16. Everything below comes from `bench/mcp-vs-grep/results/raw.jsonl`; the tables are
produced by `score.py`, not typed by hand. Method and commands: `bench/mcp-vs-grep/README.md`.

## Research question

Does a deterministic, evidence-backed dependency graph, served over MCP, improve the answers of a coding agent to
questions about the structure of a repository, compared with the same agent using text search and file reads?

## Design

| | |
|---|---|
| Repository | Graphora's own backend, `backend/src` at commit `9086cfd` (78 Python files, 237 import links) |
| Model | `qwen3:4b` through Ollama 0.40.8, local, temperature 0, context 16,384 tokens |
| Machine | Apple M3 laptop, 16 GB |
| Group A, "grep" | tools `grep`, `list_files`, `read_file` over the extracted repository |
| Group B, "graphora" | the real `graphora mcp --graph` server over stdio, its tools unchanged |
| Same for both | system prompt, agent loop, at most 12 tool calls, 300 s per question, 4,000 characters per tool result |
| Questions | 12, of six kinds: dependents, dependencies, transitive impact, cycles, definitions, reachability |
| Trials | 1 per question and group (24 runs), plus a second trial of 3 questions (see "Repeatability") |
| Scoring | by code: the last `ANSWER:` line against the expected set — precision, recall, F1, exact match |

**Ground truth.** `truth.py` reads the imports with Python's `ast` module and resolves them with its own short
resolver; it shares no code with Graphora. Compared with Graphora's graph of the same commit: 78 files, 237 links,
**0 differences**. The expected answers are computed from that independent table.

**Metrics, defined before the run.** *Exact*: the named set equals the expected set. *F1* of precision and recall
over files. *Unsupported*: files named that are not in the expected answer — *wrong* if the file exists,
*invented* if no such file exists. *No answer*: the run ended without an `ANSWER:` line (scored 0). Tool calls,
wall-clock seconds, and tokens as reported by the model server.

## Results

| group | runs | exact | f1 | precision | recall | unsupported | invented | no_answer | tool_calls | seconds | tokens_in | tokens_out |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| graphora | 12 | 8 | 0.741 | 0.7 | 0.68 | 0 | 0 | 3 | 1.667 | 199.117 | 5382.583 | 2779.917 |
| grep | 12 | 4 | 0.445 | 0.41 | 0.35 | 5 | 5 | 5 | 2.917 | 333.975 | 5027.583 | 4675.167 |

By kind of question:

| kind | graphora exact | graphora F1 | grep exact | grep F1 |
|---|---:|---:|---:|---:|
| cycles | 1/1 | 1.0 | 0/1 | 0.0 |
| definition | 2/2 | 1.0 | 1/2 | 0.5 |
| dependencies | 1/2 | 0.5 | 0/2 | 0.606 |
| dependents | 2/2 | 1.0 | 1/2 | 0.5 |
| impact | 0/3 | 0.296 | 0/3 | 0.042 |
| reaches | 2/2 | 1.0 | 2/2 | 1.0 |

By question (F1, seconds, tool calls):

| question | kind | graphora F1 | graphora s | graphora calls | grep F1 | grep s | grep calls |
|---|---|---:|---:|---:|---:|---:|---:|
| q01 | dependents | 1.0 | 116.5 | 1.0 | 1.0 | 401.2 | 2.0 |
| q02 | dependents | 1.0 | 104.8 | 1.0 | 0.0 | 327.9 | 2.0 |
| q03 | dependencies | 0.0 | 364.0 | 2.0 | 0.462 | 396.9 | 2.0 |
| q04 | dependencies | 1.0 | 227.3 | 2.0 | 0.75 | 361.6 | 1.0 |
| q05 | impact | 0.0 | 330.9 | 4.0 | 0.0 | 457.0 | 11.0 |
| q06 | impact | 0.0 | 326.2 | 2.0 | 0.0 | 370.7 | 4.0 |
| q07 | impact | 0.889 | 207.0 | 1.0 | 0.125 | 374.6 | 2.0 |
| q08 | cycles | 1.0 | 294.5 | 3.0 | 0.0 | 363.5 | 2.0 |
| q09 | definition | 1.0 | 34.9 | 1.0 | 1.0 | 157.1 | 1.0 |
| q10 | definition | 1.0 | 40.0 | 1.0 | 0.0 | 306.1 | 5.0 |
| q11 | reaches | 1.0 | 169.8 | 1.0 | 1.0 | 368.2 | 2.0 |
| q12 | reaches | 1.0 | 173.5 | 1.0 | 1.0 | 122.9 | 1.0 |

### What the numbers say

- With Graphora MCP the model answered **8 of 12** questions exactly, with grep tools **4 of 12**; mean F1 0.74
  against 0.45.
- **Unsupported files: 0 with Graphora, 5 with grep, all five invented.** In q03 the grep agent turned the import
  `graphora.agents` into `graphora/agents.py`; the real file is `graphora/agents/__init__.py`. That is exactly the
  step — from an import line to a file — that text search does not do and the graph does.
- Graphora runs were faster on average (199 s against 334 s) and used fewer tool calls (1.7 against 2.9) and fewer
  output tokens (2,780 against 4,675). **Input tokens were about the same** (5,383 against 5,028): no token saving
  on input was measured.
- Runs ended at the time limit without an answer 3 times with Graphora and 5 times with grep.

### Where Graphora did not help

- **Transitive impact of widely used files (q05: 33 files, q06: 13 files): both groups scored 0.** With Graphora
  the model called `impact` with the same arguments again and again until the time ran out, and never wrote an
  answer. The tool returned the facts; the small model did not turn a long result into an answer in 300 s. On q07
  (30 files) it did, but named 24 of 30: the 4,000-character cap cut the tool result, and the model did not page.
- **q03 (dependencies of one file): grep 0.46, Graphora 0.** Same failure: two identical calls, then the time limit.
- **q12 (reachability, "yes"): grep was faster** (123 s against 174 s). Both groups got both yes/no questions
  right; with two questions and a 50% chance level this shows nothing.

## Repeatability

Three questions were run a second time (`results/repeats.jsonl`, kept apart so the tables above are trial 1 only).

| question | kind | Graphora F1, trial 1 → 2 | Graphora s | grep F1, trial 1 → 2 | grep s |
|---|---|---:|---:|---:|---:|
| q02 | dependents | 1.0 → 1.0 | 105 → 65 | 0.0 → 0.0 | 328 → 308 |
| q07 | impact | 0.889 → 0.889 | 207 → 210 | 0.125 → 0.0 | 375 → 369 |
| q10 | definition | 1.0 → 1.0 | 40 → 36 | 0.0 → 0.0 | 306 → 333 |

Graphora's three answers were identical in both trials. The grep runs changed: q07 gave two files in trial 1 and
ran out of time in trial 2, and in an earlier two-question smoke test (not part of the results) grep answered q02
exactly in 279 s — just under the limit. So with this model the grep group sits close to the 300-second limit, and
some of its zeros are "too slow", not "wrong". Temperature 0 does not make runs identical; three repeated
questions are too few to estimate variance.

## Limitations

1. **Small.** One repository of 78 files, one language, 12 questions, one trial each. No statistical test is
   meaningful at this size; the differences are observations, not proof.
2. **One small local model.** `qwen3:4b` is slow on this laptop (a single answer often takes minutes), so the
   300-second limit ended 8 of 24 runs. A larger or faster model may change both groups, in either direction.
3. **Structural questions only.** All six kinds are what Graphora is built for. Questions about what code *does*,
   where reading files is the right tool, are not in the set; the result says nothing about them.
4. **Shared convention.** "A imports B" means the file defining the imported module or name; a parent
   `__init__.py` that Python also executes is not counted. `truth.py` and Graphora share this convention.
5. **The output cap** also cuts Graphora's long answers (q05, q07), so those partly measure the cap.
6. **Authors' benchmark.** The questions were written by the same session that built the tool. The ground truth is
   independent, the choice of questions is not.
7. **Code changed between trials.** After trial 1 a review made the runner return a tool error to the model
   instead of ending the run. No trial-1 run ended with such an error (all 8 failed runs are time limits), so
   trial 1 is unaffected; trial 2 ran with the fixed runner.

## Conclusion

On structural questions about one Python repository, the same small model was more often exactly right, never
named a file outside the expected answer, and was faster when it used Graphora's graph over MCP than when it used
grep and file reads. The benefit was clear for direct dependents, cycles and definitions, and absent for the
largest impact questions, where the model failed to answer in time with either tool set. The result is a small,
reproducible observation in Graphora's own territory, not a general claim about coding agents.

## Reproduce

```
cd backend
uv run python ../bench/mcp-vs-grep/truth.py --check ../bench/mcp-vs-grep/work/graph.json
uv run python ../bench/mcp-vs-grep/run.py --model ollama:qwen3:4b
uv run python ../bench/mcp-vs-grep/score.py
```
