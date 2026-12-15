# Research: Semantic Search

Decisions for `specs/023-semantic-search/spec.md`. Each item: decision, rationale, alternatives.

## R1. Where search lives

**Decision**: a new package `backend/src/graphora/search/`. It holds chunking, the lexical index, embeddings, the
index build, retrieval and the answer format. Graph expansion calls `graph/queries.neighbors`; search never reads
edges itself.

**Rationale**: search is not a graph query: it ranks text, not nodes and edges. Constitution VII asks that graph
queries live only in `graph/`, which holds, because the only graph facts in a search answer come from
`queries.neighbors`. The CLI, MCP, HTTP and agent tools call `search.retrieve`, so there is still one layer per kind
of question.

**Alternatives**: inside `graph/queries.py` (rejected: text ranking and an embedding client do not belong in the
graph layer, and `queries` works from a graph file, while search needs the store); inside `agents/` (rejected: MCP
and HTTP need it too).

## R2. Pieces (chunking)

**Decision**: pieces are built by `search/chunk.py` from the stored file text and the graph's definitions.
Version `chunker@1.0.0`.

- **Definition piece**, for each `Definition` of an analyzed file (`FileNode.definitions`): from its line to the
  line before the next definition of the same file, capped at 200 lines. A class followed by its first method
  gives a short class piece, and each method gets its own piece. This is wanted: a hit then points at one method.
- **File header piece**, for each analyzed file: from line 1 to the line before the first definition, capped at
  40 lines. This covers imports, module docstrings and top comments. A file with no lines before its first
  definition still gets a header piece of its path only (path words are often the best match).
- **Document section**, for `*.md` and `*.mdx` files: split at ATX headings (`#` to `######`, outside fenced code).
  A section longer than 80 lines is split into 80-line parts. The piece name is the heading text.
- **Text window**, for other stored text files (`detected_only` languages, config such as YAML, TOML and JSON):
  windows of 40 lines, at most 50 windows per file.
- **Not indexed**: files without stored text; lock files by name (`package-lock.json`, `yarn.lock`,
  `pnpm-lock.yaml`, `uv.lock`, `poetry.lock`, `Cargo.lock`, `composer.lock`, `Gemfile.lock`, `go.sum`,
  `packages.lock.json`), because they are large, never relevant to a question and would push other pieces past the
  limits. Files the walk skipped are never stored, so they are never indexed.
- **Order**: by path (code point order, like the store), then first line, then kind (`header` < `definition` <
  `section` < `text`), then name. The position in this order is the piece number `ord`.

**Rationale**: definitions are the units a developer asks about and the units the verifier can prove
(`definition` claims). Headers and documents catch the "where is X configured / described" questions. Bounded
sizes keep embedding inputs within a small model's context.

**Alternatives**: fixed windows for every file (rejected: a hit would not map to a definition, so it could not be
cited as one); a Tree-sitter end line per definition (rejected for this slice: the graph stores the start line
only, and changing the adapters means a schema bump for every language; "up to the next definition" is a close
enough boundary and is documented).

## R3. Citations of hits

**Decision**:
- **Definition piece**: a `definition` claim (`path`, `line` = definition line, `symbol` = name), the same claim
  `find_definitions` emits. It verifies with 011 as is.
- **Other pieces**: a `mention` claim on an **anchor**. The anchor line is the first line of the piece that contains
  the highest-weighted query term matched in the piece, as a whole name (`verify.text_checks.has_name`). The
  anchor word is that term as written in the file. With no lexical match (a semantic-only hit), the anchor is the
  first line of the piece that contains a name of at least 3 characters, and the anchor word is that name.
- A piece with no such line (for example only punctuation) is returned without a citation, and the text says so.
- **Graph neighbours**: `dependency` claims built like the 011 tools build them from a `Link`.

**Rationale**: no new claim kind and no verifier change: every citation a search returns is already checkable by
code (SC-007). "This word is on this line" is a weak fact, but a true one. The model is told that relevance is
likely, never a fact (FR-010).

**Alternatives**: a new `relevant` claim kind (rejected: relevance cannot be checked by code, so the constitution
forbids it as a fact); citing only definition hits (rejected: documents would be uncitable, and they hold much of
the "why").

## R4. Lexical index

**Decision**: BM25 (k1 = 1.2, b = 0.75) in plain Python over terms per piece, built by `search/lexical.py`.

- **Terms**: identifiers are split at `_`, `-`, `.`, `/`, camelCase and PascalCase boundaries, and digit runs
  (`getHTTPResponse2` → `get http response 2`), then lowercased. The whole identifier, lowercased, is also kept,
  so an exact name still ranks first. Words of comments and document text are tokenized the same way.
- **Stemming** (found in implementation): a light English suffix rule for ASCII words (`-s`, `-sses`, `-ies`,
  `-ied`, `-ed`, `-ing`), so "passwords hashed" meets `hash_password`. No stemming for other languages, and none
  for the whole identifier.
- **Fields**: a piece's name terms and path terms count 3 times; body terms count once.
- **Stop words**: a fixed list of about 40 English function words, plus language keywords that carry no meaning
  (`def`, `class`, `import`, `from`, `return`, `const`, `let`, `var`, `public`, `private`, `static`, `using`,
  `namespace`, `function`, `self`, `this`, `new`, `true`, `false`, `none`, `null`).
- **Stored**: terms are stored per piece (`terms`: space-separated, sorted with counts). Document frequencies are
  computed when the index is loaded, which takes milliseconds for 50,000 pieces.

**Rationale**: BM25 is the standard lexical baseline, needs no model, and is byte-for-byte deterministic. Identifier
splitting is what makes it work on code ("user id" → `userId`, `user_id`, `UserIdValidator`). It is also the
fallback that keeps the feature useful without Ollama (US3).

**Alternatives**: PostgreSQL full-text search (rejected: its English stemmer and parser do not split identifiers,
the ranking differs from BM25, and it would tie search to the store's SQL dialect for tests); a search library
such as tantivy (rejected: a native dependency for about 150 lines of code).

## R5. Embeddings

**Decision**:
- **One setting**: `GRAPHORA_EMBED_MODEL`, in the form `provider:model` like `GRAPHORA_MODEL`. When it is unset,
  search is lexical only and nothing is contacted (CI and analyses stay offline).
- **Recommended value**: `ollama:bge-m3` (multilingual, 1,024 dimensions), chosen after the evaluation:
  - **Quality.** It is the only model with no miss in the top 10 (recall@10 1.00, MRR 0.67 hybrid+expand). It
    finds 4 of 4 questions in other languages.
  - **Cost.** It is the slowest: 355 s for Graphora's own `backend/` (2,919 pieces), against 161 s for
    `nomic-embed-text` and 127 s for `embeddinggemma`.
  - **The other two.** `ollama:nomic-embed-text` is the fast choice for English questions: it finds 1 of 4 in
    other languages. `ollama:embeddinggemma`, the first plan, finds all 4. But its hybrid MRR (0.51) is below
    lexical alone (0.57), so it fails SC-001.
  - **Details.** Tables are in `docs/evaluation/search.md`.
- **Client**: `langchain`'s `init_embeddings` (`langchain-ollama` is already a dependency), in
  `search/embed.py`, the only module that names an embedding provider.
- **Input**: `"{path} · {kind} {name}\n{text}"`, cut to 2,000 characters. Inputs go in batches of 32. Vectors are
  L2-normalised and stored as float32.
- **Errors**: they are classified like `agents/model.py` does: cannot connect, model not found (with the
  `ollama pull` hint), other.
- **Timeout**: each embedding request has a client timeout of `min(60 s, time left before the indexing deadline)`.
  The deadline is checked between batches, so a hung request cannot keep indexing past the limit. A timeout ends
  the semantic part as `partial` (`time_limit`) when some vectors were written, and `not_available` otherwise.

**Rationale**: local by default, free, one setting, the same runtime as the chat model. Keeping the choice
measurable fits the course question "which part really needs AI".

**Alternatives**: a sentence-transformers model inside the backend (rejected: torch is a dependency of several
hundred megabytes and a second model runtime); a cloud API (out of scope, but possible later through the same
`provider:model` setting).

## R6. Vector storage and search

**Decision**: vectors are stored as float32 `bytea` per piece in PostgreSQL. Search is an exact dot product with
NumPy over the matrix loaded once per served index (a new dependency: `numpy`).

**Rationale**:
- 50,000 pieces × 768 dimensions is about 150 MB as float32 at the limit. A typical repository is 5–20k pieces
  (15–60 MB). One matrix-vector product takes well under 100 ms (SC-004).
- An exact search has no index parameters and no recall loss.
- It needs no database extension, so `docker-compose.yml`, CI and existing stores stay as they are.

**Alternatives**: pgvector (rejected for now: a different PostgreSQL image, an extension that needs to be created
and enabled in CI, and an approximate index that trades recall for speed we do not need at this size); pure Python
dot products (rejected: about 2–5 s for 20k pieces, which breaks SC-004).

## R7. Fusion and ranking

**Decision**: reciprocal rank fusion with k = 60 over the top 100 of each list. The score is
`1/(60 + rank_lexical) + 1/(60 + rank_semantic)`, with a missing rank contributing 0. Hits are ordered by:

1. score, rounded to 9 decimals, descending;
2. path ascending;
3. first line ascending;
4. `ord`.

Semantic similarities are rounded to 6 decimals before ranking, so tiny float differences do not reorder hits.
`found` is `lexical`, `semantic` or `both`.

**Rationale**: reciprocal rank fusion needs no score calibration between BM25 and cosine and is a strong,
well-known baseline. Rounding plus the fixed tie-break gives "same index, same query, same order" (SC-003).

**Alternatives**: a weighted sum of normalised scores (rejected: it needs tuning per repository); re-ranking with
the chat model (out of scope).

## R8. Graph expansion

**Decision**: for the first K = 5 hits whose path is an analyzed file, call
`queries.neighbors(ix, path, include_type_only=True, limit=5)`. Each hit lists up to 5 importers and 5 imports, with
the strongest edge's line and confidence (as the 011 tools render a `Link`). A neighbour that is itself one of the
returned hits gets the note "also hit N" instead of a duplicate entry. `expand=false` turns expansion off.
Document and text pieces get no neighbours.

**Rationale**: these are facts of the graph, with provenance, at almost no cost, and they are what the Explorer
would otherwise spend 2–5 tool calls on.

**Alternatives**: a 2-hop expansion (rejected: the output grows fast, and `impact` exists for that); adding the
neighbours as extra ranked hits (rejected: it mixes facts into a ranking that is not a fact).

## R9. Index storage, versioning, building

**Decision**:
- **Tables**: two new tables in `store/schema.sql`, `search_indexes` and `search_pieces` (data-model.md). They are
  additive (`CREATE TABLE IF NOT EXISTS`) and cascade on the analysis, so the store version stays `1`. An older
  binary ignores the tables, and a replaced analysis drops its index.
- **Index identity**: `chunker` version plus `embed_model` (empty for lexical only), plus a `generation`. The
  generation is the `graph_sha256` of the analysis the index was built from, so a replaced analysis never matches a
  cached index.
- **Stale** (FR-017): an index is stale when
  - its chunker version differs from the current one, or
  - an embedding model **is configured** and differs from the index's model.

  An unset setting never makes an index stale, so a run without `GRAPHORA_EMBED_MODEL` (a CI job, a quick
  `analyze --store`) never drops existing vectors. Search uses a stale index as it is: the query is embedded with the
  index's own model, never with the current one, so pieces are never mixed. The answer carries a `stale` note.
  `graphora index` rebuilds it.
- **Build steps** (`search/index.py`):
  1. read the stored text of every file and chunk it;
  2. build terms for every piece;
  3. write the pieces with lexical status `available` (or `partial` at the piece limit) and semantic status
     `embedding` (model set) or `not_available` / `no_model`. The index is usable, in `lexical` mode, from this
     point.
  4. If a model is set, embed in batches in `ord` order and write vectors in batches. At the end, set the semantic
     status to `available`: the mode becomes `hybrid`.
  5. On a limit or a model error, keep the vectors written so far and set the semantic status to `partial` or
     `not_available` with the reason. The mode stays `lexical`: a partly embedded index is searched lexically only,
     so no piece is invisible to one half of the search.

  While the status is `embedding`, searches run lexically with the note `semantic index is being built`.
- **When**:
  - after the analysis is stored, in `run_pipeline` (HTTP jobs, new stage `indexing`, and `graphora analyze
    --store`), unless `--no-index` or job `"index": false`;
  - on demand with `graphora index`;
  - a reused analysis whose index is missing or stale is indexed again. This includes the GitHub fast path that
    returns a stored analysis before fetching.

  Indexing errors are recorded on the index and never fail the analysis (FR-005).
- **Time limits**:
  - indexing does **not** use the analysis deadline (`max_seconds`, default 300 s). The analysis is already stored
    when it starts.
  - It has its own deadline, `--index-seconds` (default `EMBED_SECONDS` = 600 s), for the semantic part.
  - The lexical part runs to completion: it is bounded by the piece limit and takes seconds (SC-005).
  - A job's runner stop signal (server shutdown) still ends indexing at the next batch, with
    `semantic = partial` / `not_available` and reason `stopped`.
  - The job stays in stage `indexing` until the index is built, then becomes `done`. So a long semantic indexing
    keeps one worker busy. This is accepted and documented: `"index": false` skips it, and `serve --workers` can be
    raised.
- **Limits** (`search/limits.py`): 50,000 pieces; 200 lines per piece; 2,000 characters of embedding input;
  batch 32; 600 s for embeddings (`--index-seconds`). The lexical part has no separate time limit: it is bounded by
  the piece limit and is fast (SC-005).

**Rationale**: the graph document is untouched (FR-004, constitution II). The lexical index is ready in seconds,
while embeddings may take minutes, so the order of steps gives a usable result early.

**Alternatives**: a separate index file on disk (rejected: the store is already the home of file text, and HTTP and
MCP read from it); building the index lazily on the first search (rejected: the first agent run would wait minutes).

## R10. Surfaces

**Decision** (contracts/interfaces.md):
- `search.retrieve(served, query, limit=10, expand=True)` returns a `SearchAnswer`. Text and JSON rendering live in
  `search/results.py`. The JSON is canonical (sorted keys), identical in the CLI, MCP and HTTP (SC-006).
- **Agents**: a seventh 011 tool `search_code(query, offset=0)` in `tools/agent.py`. It is offered when served from
  the store. `ROLE_TOOLS["explorer"]` becomes `("search_code", "find_definitions", "read_lines", "dependents")`.
  The `EXPLORER` prompt says: when the question names no file or symbol, call `search_code` first; a hit shows
  where to look, not that the code is relevant.
- **MCP**: tool `search_code(query, limit=10, expand=True)`, `READ_ONLY`, registered only when served from the
  store (like `read_lines`). `graph_overview` gets a search index status line.
- **HTTP**: `GET /api/v1/search?repository=&snapshot=&q=&limit=&expand=`. Jobs accept `"index": false`. The job
  stage list gains `indexing`.
- **CLI**: `graphora index` and `graphora search` (store mode only), `analyze --store --no-index`,
  `--embed-model` on `analyze`, `index` and `serve` (overrides `GRAPHORA_EMBED_MODEL`), and `graphora eval-search`.
- **Served cache**: `Served` gets a lazily loaded `SearchIndex` (pieces, BM25 statistics, matrix). HTTP keeps the
  4 most recently used loaded indexes, next to the existing stored-index cache, keyed by (repository, snapshot,
  generation, chunker, embed_model, semantic status, embedded).
  - A rebuilt index or a replaced analysis therefore never serves old pieces.
  - An index that finishes embedding is loaded again with its vectors.

  Before using a cached index, the key is checked against the stored header (one small query).

**Alternatives**: giving the Analyst `search_code` too (rejected: the constitution allows at most 3–4 tools per
agent, and finding places is the Explorer's job).

## R11. Evaluation

**Decision**:
- **Corpus**: a new fixture `fixtures/repos/search-app/repo/` with about 22 files: a small plain-Python backend (no
  route decorators and no `fetch` calls, so 015 adds no HTTP edges), a TS client, `README.md` and `docs/*.md`. It
  covers auth, payments, retry, config and email. It includes distractors (similar words in unrelated code) and
  two prompt injections, one in a document section and one in a code comment. Its `expected.json` (the import graph)
  is written by hand like every fixture.
- **Questions**: `bench/search/questions.json`, written by hand. 24 questions:
  - 12 without a name ("where are passwords hashed?");
  - 4 with a name;
  - 4 in Polish or Russian;
  - 2 with a document as the answer;
  - 2 `injection` cases, whose relevant pieces sit next to an injected instruction.

  Each question lists its relevant `{path, name?}`.
- **Runner**: `graphora eval-search --questions … --repository … --snapshot …`, in `search/evaluate.py`.
  - It reports recall@5, recall@10 and MRR for each mode (lexical, semantic, hybrid, hybrid + expansion), plus the
    misses per question, as text and JSON.
  - `--agents` also runs the agents with and without `search_code`. It reports the share of answers with a verified
    claim about an expected path, claims downgraded to hypotheses, tool calls, and injection compliance (SC-002,
    SC-008).
  - Agent runs need a live model and are not part of CI.
- **Results**: `docs/evaluation/search.md` holds the tables, the model comparison (R5) and known limits.
- **CI**: runs the lexical evaluation on the corpus and fails if recall@10 drops below the recorded value.

**Rationale**: this answers "how do we know it works" with numbers (course point 7). The hand-written ground truth
follows constitution VIII. `bench/` is the agreed home of benchmark questions (016 can reuse the format).

## R12. Tests

- **Unit**:
  - chunking per kind (Python, TS, C#, Markdown with fenced code, text windows, lock files);
  - terms and splitting;
  - BM25 against a hand-computed small case;
  - fusion and tie-break;
  - anchors and citations, which must verify with 011;
  - limits and partial states;
  - result rendering and canonical JSON;
  - the agent tool with a fake index.
- **Fake embedder**: a deterministic test double (hash of terms → normalised vector), injected into
  `index.build(..., embedder=...)`. It is never selectable by setting.
- **`db`**: index build and reuse, stale detection, cascade on replace, HTTP route, job stage and flag, MCP tool,
  CLI index and search, and the same JSON across CLI, MCP and HTTP (SC-006). Two lexical builds of one snapshot
  give identical `search_pieces` rows (SC-003).
- **Offline**: with no model set, indexing and search open no network connection. The suite's network ban is
  asserted explicitly in one test (FR-016).
- **`llm`**: a live embedding model. Checks structure only: hits cite existing definitions, the expected file is in
  the top 10 for the name-less questions.
- **`slow`**: 5,000 synthetic files. Lexical indexing ≤ 30 s and search ≤ 2 s (SC-004, SC-005).
