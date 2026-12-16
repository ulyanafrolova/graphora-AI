# Defense Q&A — Graphora

Short, technically accurate answers, each grounded in the implementation. Paths are relative to the repository.

**1. Why is Graphora deterministic?**
The graph is built by code only: Tree-sitter parses, per-language resolvers map imports to files, and the result is
serialized canonically — nodes and edges sorted, no timestamps, no set or dict iteration order
(`graph/serialize.py`). NetworkX graphs are filled in sorted order so traversal order is fixed (`graph/queries.py`,
`_digraph`). No language model takes part in analysis. The same snapshot therefore gives the same bytes, and tests
assert it (for example `test_folder_components_same_bytes_twice`).

**2. Why not simply give the repository to an LLM?**
An LLM answer is a one-off: it cannot be reproduced, and it has to be checked again. Dependency questions are also
exactly where text search is weak: an import line must be *resolved* to a file and followed through several files.
Graphora computes that once per commit and gives the model the result as a tool. We measured it: see
`bench/mcp-vs-grep` and question 11.

**3. How does import resolution work?**
Per language, in `resolve/`. Python: per-project source roots from `pyproject.toml` / `setup.cfg` (read as data),
relative imports, packages and `__init__.py` barrels. TS/JS: relative paths, index files, `tsconfig` `paths` and
`references`, workspaces; `node_modules` is never read. C#: a namespace index plus type references give exact
file → file links; `.csproj` and `.sln` are parsed as XML, MSBuild is never run. External packages become their
own nodes.

**4. How do you prevent hallucinations?**
The model never states a fact on its own authority. The Analyst must turn each statement into a structured claim
with a citation; the Reviewer is plain code (`verify/`), which checks that the file is in the snapshot, the line
holds the name, and the link exists in the graph. A claim that fails is sent back for revision (at most 2) and is
otherwise shown as a *hypothesis* with the reason. The final text is built from verified claims. The UI shows the
three classes apart: verified fact, likely, hypothesis.

**5. What happens when an import cannot be resolved?**
It is never guessed. The edge points to an `unresolved` node with a reason (`not_found`, `dynamic`,
`other_project`, …), it is excluded from the dependency links, and every answer carries a completeness note with
the number of unresolved imports. The UI lists them for the selected file.

**6. What is the difference between resolved and heuristic edges?**
`resolved`: the import is written in code and its target was found by the language's rules. `heuristic`: a likely
link that code does not state, for example a frontend `fetch("/api/login")` matched to a backend route by its
URL, or a Python package found in an ancestor folder. Heuristic links are drawn dashed, called "likely", and any
chain that passes through one is itself only likely.

**7. How do you handle large repositories?**
Limits at ingest (50 MB, 5,000 files, 5 minutes by default), skipped folders (`node_modules`, `.venv`, `dist`, …),
analysis once per snapshot with the result cached in PostgreSQL (file blobs deduplicated by hash). In the UI the
default view is components, not files, with bundled links; an end-to-end test keeps a 5,000-file snapshot
responsive.

**8. What is the role of Tree-sitter?**
It turns source text into a syntax tree without running anything. The adapters (`adapters/`) walk the tree to
extract imports, definitions and exports with line and column. It is error-tolerant, so one broken file does not
stop the analysis. Tree-sitter does not resolve imports — that is our code.

**9. Why PostgreSQL?**
The store keeps one graph document per (repository, snapshot) byte for byte, plus file contents deduplicated by
SHA-256, so repeated analysis is a cache hit and the API, the agents and MCP read the same stored facts. The graph
itself is small enough to load into NetworkX per request; we did not need a graph database.

**10. Why MCP?**
It is the standard way coding agents take tools. Graphora does not compete with Claude Code or Cursor; over MCP it
gives them the map. The server runs over stdio, is read-only, and serves one snapshot.

**11. How is the benchmark fair?**
Same model, same options (temperature 0), same system prompt and answer format, same budgets (12 tool calls,
300 s, 4,000 characters per tool result), same commit. The only difference is the tool set. The ground truth is
computed without Graphora (Python `ast`) and then compared with Graphora's graph: 237 links, 0 differences.
Scoring is by code — precision, recall, F1 — with no judge model. Limits: one repository, one small local model,
12 questions, one trial each, and all questions are structural — Graphora's own territory.

**11a. And what did it show?**
With Graphora MCP the model was exactly right on 8 of 12 questions, with grep tools on 4 of 12 (mean F1 0.74
against 0.45). It named 0 files outside the expected answer with Graphora and 5 with grep — all five invented,
e.g. `graphora/agents.py` for the package `graphora/agents/__init__.py`. It was faster (199 s against 334 s per
question). Where it did not help: on the two largest impact questions both groups ran out of time and scored 0,
and input tokens were about the same. It is a small observation, not a statistical proof
(`docs/autonomous-session/BENCHMARK_REPORT.md`).

**12. What are the limitations?**
Static analysis only: dynamic imports, reflection and dependency injection are not seen (they are counted as
unresolved, not hidden). Three languages are fully analyzed. Links are between files, not between functions, so
impact is an upper bound: "may be affected". Hotspots need git history, which a ZIP does not have. Small local
models are slow. Change impact reads one snapshot; it does not diff two commits.

**13. Why are only three languages fully supported?**
Detecting a language is easy; resolving its imports is the hard part, and every module system differs. We chose
depth over breadth: a language is either fully analyzed or honestly reported as "detected only" in the coverage
panel — never half-analyzed with guessed links.

**14. How do you protect against prompt injection?**
Tools are read-only, so an injected instruction has nothing destructive to call. File text is passed to the model
inside a marked data block and the prompts say it is data, not instructions. Most importantly, the model's output
is not trusted: a claim caused by injected text still has to pass the code verifier. Tests cover hostile file
names and contents (`tests/e2e/hostile.spec.ts`, safety tests in the backend).

**15. What would you implement next?**
Merging semantic search (PR #53); an architecture diff between two snapshots for real pull requests; a call-level
graph inside files, which would make impact narrower and unlock the planned Security screen (paths from HTTP
routes to risky calls); a larger benchmark with more repositories and models.

**16. Is the Reviewer an LLM?**
No. It is deterministic Python in `verify/claims.py`, `graph_checks.py` and `text_checks.py`. That is the point of
the design: the checker cannot be talked into anything.

**17. What exactly is your own contribution, and what is a library?**
Libraries: Tree-sitter (parsing), NetworkX (graph algorithms), LangGraph/LangChain (agent loop), FastAPI,
Cytoscape.js. Ours: the adapters and resolvers, the graph schema with provenance, the queries, the claim model and
verifier, the agents' roles and prompts, the MCP server, the UI and the benchmark.
