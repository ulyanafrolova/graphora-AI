# Implementation Plan: Semantic Search

**Branch**: `023-semantic-search` | **Date**: 2026-12-14 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/023-semantic-search/spec.md` (issue #52)

## Summary

This slice adds retrieval over a stored snapshot, so the agents can start from a question that names no file or
symbol.

What it adds:

- **Search package** (`graphora/search/`, new):
  - **Chunking**: pieces per definition, file header, Markdown section and text window, from the stored text and
    the graph's definitions (R2).
  - **Lexical index**: BM25 with identifier splitting, in plain Python (R4).
  - **Embeddings**: optional, local through Ollama, one setting `GRAPHORA_EMBED_MODEL` (R5).
  - **Vector search**: an exact NumPy search over float32 vectors stored in PostgreSQL (R6).
  - **Ranking**: reciprocal rank fusion with a fixed tie-break (R7).
  - **Graph expansion**: the first 5 hits get their neighbours through `queries.neighbors` (R8).
- **Store**: two additive tables, `search_indexes` and `search_pieces`, cascading on the analysis. The store
  version is unchanged (R9).
- **Indexing**: after `store.put` in the HTTP job pipeline (new stage `indexing`) and in `analyze --store`, and on
  demand with `graphora index`. Lexical first, embeddings after, never failing the analysis (R9).
  - Its own deadline (`--index-seconds`), separate from the analysis deadline.
  - An unset model setting never makes an index stale, so vectors are not dropped (R9, FR-017).
- **Interfaces** (R10, contracts/interfaces.md):
  - a seventh agent tool `search_code`, given to the Explorer (4 tools), plus a prompt update;
  - MCP tool `search_code`;
  - `GET /api/v1/search`;
  - CLI `index`, `search` and `eval-search`; `--no-index` and `--embed-model`.
- **Evaluation** (R11):
  - the fixture `search-app`, with a hand-written `expected.json`;
  - 24 hand-written retrieval questions in `bench/search/`;
  - `graphora eval-search`, for retrieval metrics per mode and agents with and without search;
  - results in `docs/evaluation/search.md`;
  - a CI floor on lexical recall@10.

What it does not change:
- the graph document and its schema (no version bump);
- the adapters and resolvers;
- the verifier: search citations are the existing `definition`, `mention` and `dependency` claims;
- the Analyst and Reviewer;
- the UI (a search box is a later slice).

## Technical Context

**Language/Version**: Python ≥ 3.12 (unchanged)

**Primary Dependencies**:
- new: `numpy` (exact vector search, R6);
- existing: `langchain` `init_embeddings` with `langchain-ollama` for embeddings, psycopg, FastAPI, the MCP SDK,
  NetworkX through `graph/queries`.

**Storage**: PostgreSQL 17, two new tables (data-model.md), created idempotently by `schema.sql`. No extension.

**Testing**: pytest.
- Unit tests with a deterministic fake embedder.
- `db` tests for the store, HTTP, MCP, CLI and jobs.
- `llm` tests with a live embedding model, skipped by default.
- One `slow` performance test.
- Golden `expected.json` for the new fixture.
- A CI floor on lexical recall.

**Target Platform**: backend library, CLI, `graphora serve`, MCP; CI offline with PostgreSQL, no Ollama

**Project Type**: a new library package plus CLI, HTTP, MCP and agent surfaces in the existing backend

**Performance Goals**:
- SC-004: search ≤ 2 s for 5,000 files;
- SC-005: lexical indexing ≤ 30 s, semantic ≤ 10 min for 5,000 files with the recommended model on a laptop.

**Constraints**:
- no code of the analyzed repository is run;
- only the configured embedding model's address is contacted;
- text is data and bounded;
- the graph document is untouched;
- an index never mixes two chunker versions or two models;
- limits: 50,000 pieces, 200 lines per piece, 2,000 input characters, batch 32, 600 s embedding time.

**Scale/Scope**: one index per stored (repository, snapshot); up to the existing 5,000-file analysis limit

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Status | How |
|---|---|---|
| I. Never execute analyzed code | Pass | Chunking reads stored text as data. Embedding sends text to the model as input only. Every new tool (agent `search_code`, MCP `search_code`, HTTP GET) is read-only |
| II. Deterministic output | Pass, with a note | The graph document is unchanged and stays byte-identical. Pieces, terms, the lexical index and lexical answers are byte-identical for the same snapshot. Hybrid answers are identical for the same index and query: scores are rounded and ties broken by path and line. Vectors from another machine or model version may differ; see Complexity Tracking |
| III. Provenance on every edge | Pass | No edges are added. Neighbours shown in a search answer are existing edges, with their `file:line@snapshot`, confidence and extractor |
| IV. Honest confidence | Pass | Every answer states its mode and why semantic search is missing, partial or stale. Relevance is never a fact and is phrased as likely. A missing index is `not_available` with a reason |
| V. Facts by code, words by LLM | Pass | Ranking is code. The embedding model only produces vectors and is never asked a question. Hits are cited with claims the 011 verifier already checks (R3). The Explorer's step budget is unchanged |
| VI. Analyzed content is data | Pass | Snippets are wrapped as data, like `read_lines`, cut to 8 lines × 200 characters (4 lines in the agent tool), and fit `MAX_CHARS`. The tool and MCP descriptions are fixed text. Injection cases are in the evaluation (SC-008) |
| VII. One graph query layer | Pass | Search ranks text in `search/`. Its only graph facts come from `queries.neighbors`. The CLI, MCP, HTTP and the agent tool all call `search.retrieve` |
| VIII. Golden tests as ground truth | Pass | The new fixture has a hand-written `expected.json`. Retrieval questions are hand-written. Agent tests assert structure only (citations verify, the expected file is found) |
| Technical constraints: 3–4 tools per agent | Pass | Explorer: `search_code`, `find_definitions`, `read_lines`, `dependents` |
| Technical constraints: provider by configuration | Pass | `GRAPHORA_EMBED_MODEL` / `--embed-model`; `search/embed.py` is the only module naming an embedding provider |

Post-design re-check (after data-model.md and contracts/): unchanged. No violations; one dependency and one
determinism note are recorded below.

## Project Structure

### Documentation (this feature)

```text
specs/023-semantic-search/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   └── interfaces.md
├── checklists/requirements.md
└── tasks.md                     # /speckit-tasks
```

### Source Code (repository root)

```text
fixtures/repos/search-app/                # new corpus: repo/ + expected.json (by hand)
bench/search/questions.json               # new: 24 retrieval questions (by hand)
docs/evaluation/search.md                 # new: results, model comparison, limits
backend/
├── pyproject.toml                        # + numpy
├── src/graphora/
│   ├── search/                           # new
│   │   ├── __init__.py                   # retrieve(), build_index(), CHUNKER_VERSION
│   │   ├── chunk.py                      # pieces (R2)
│   │   ├── terms.py                      # identifier splitting, stop words, field weights (R4)
│   │   ├── lexical.py                    # BM25 (R4)
│   │   ├── embed.py                      # setting, init_embeddings, errors, Embedder protocol (R5)
│   │   ├── index.py                      # build: lexical then semantic, limits, states (R9)
│   │   ├── loaded.py                     # SearchIndex in memory: pieces, BM25 stats, matrix (R6, R10)
│   │   ├── retrieve.py                   # fusion, tie-break, anchors, citations, expansion (R3, R7, R8)
│   │   ├── results.py                    # Hit, SearchAnswer, render_text, dumps
│   │   ├── limits.py                     # piece, line, char, batch, time limits
│   │   └── evaluate.py                   # eval-search runner (R11)
│   ├── store/schema.sql, store.py        # search tables; put/get/delete index, pieces, vectors
│   ├── pipeline/run.py, jobs.py          # stage indexing, index flag, result summary
│   ├── tools/agent.py                    # search_code tool (seventh)
│   ├── agents/tools.py, prompts.py       # Explorer gets search_code; prompt line
│   ├── mcp/served.py, server.py          # lazy SearchIndex on Served; search_code tool; overview line
│   ├── api/routes.py (+ search.py)       # GET /api/v1/search; info; jobs index flag
│   └── cli/__init__.py                   # index, search, eval-search; --no-index, --embed-model
└── tests/
    ├── unit/test_search_chunk.py         # kinds, boundaries, Markdown fences, lock files, order
    ├── unit/test_search_terms.py         # splitting, stop words, weights
    ├── unit/test_search_lexical.py       # BM25 against a hand-computed case
    ├── unit/test_search_retrieve.py      # fusion, tie-break, anchors, citations verify, expansion, notes
    ├── unit/test_search_index.py         # states, limits, partial, stale (fake embedder, fake store)
    ├── unit/test_search_tool.py          # agent tool window, cut, failures, Explorer tool list
    ├── unit/test_search_evaluate.py      # metrics on a hand-made ranking
    ├── integration/test_search_store.py  # db: build, reuse, stale, cascade on replace
    ├── integration/test_search_surfaces.py  # db: CLI, MCP, HTTP same JSON; jobs stage and flag
    ├── integration/test_search_eval.py   # db: lexical recall floor on search-app
    ├── integration/test_search_live.py   # llm: live embeddings, structure only
    ├── integration/test_search_performance.py  # slow: SC-004, SC-005 (lexical)
    └── golden/                           # search-app picked up by the fixture loop
```

**Structure Decision**:
- `search/` is a new package. Ulyana implements the whole feature, including the MCP tool in Anna's `mcp/`
  (agreed with Anna, see spec Assumptions).
- Graph facts stay in `graph/` (constitution VII).
- The verifier is unchanged.

## Coordination

- **Shared files**:
  - `CLAUDE.md` gets the `index`, `search` and `eval-search` commands and the `GRAPHORA_EMBED_MODEL` line;
  - `fixtures/repos/search-app/expected.json` is new, written by hand.

  Both go in this PR; Anna is told in the PR description.
- **`bench/`** is shared. `bench/search/questions.json` uses a format the 016 benchmark can reuse.
- **Frontend**: no change. `GET /api/v1/info` gains a `search` key, which the UI ignores.

## Commits

- A commit after every plan and tasks phase, and more than one per phase where a phase has separable parts (for
  example chunking + terms, then the store, then surfaces).
- Small lowercase English messages.
- This plan is committed as `plan: 023 semantic search`.

## Complexity Tracking

| Item | Why Needed | Simpler Alternative Rejected Because |
|---|---|---|
| New dependency `numpy` | An exact vector search over 5–50k pieces must answer within 2 s (SC-004) | Pure Python dot products take seconds at 20k pieces. pgvector needs a different database image, an extension in CI, and an approximate index we do not need at this size |
| Hybrid ranking depends on model vectors (constitution II note) | Semantic search is the point of the feature (US1, multilingual questions) | Lexical only is fully deterministic and stays available. **Containment**: it is not part of the graph document. The index records the model, and queries use the index's own model. Scores are rounded and ties broken by path and line, so the same index and query give the same bytes. Relevance is never a fact, and only the citations (checked by code) are |
