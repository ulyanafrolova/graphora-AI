# Feature Specification: Semantic Search

**Feature Branch**: `023-semantic-search`

**Created**: 2026-12-14

**Status**: Draft

**Input**: User description: "023 semantic search" — issue #52: semantic code search for the agents (GraphRAG).
Find code of a stored snapshot by meaning, expand the hits through the graph, and hand them to the model as cited,
verifiable context. Retrieval is lexical (always) plus semantic (local embeddings, when configured), fused into one
ranking; the hits are never facts, only places to look.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - The agents answer questions that name no file or symbol (Priority: P1)

A developer asks Graphora "Where is authentication handled?" about a stored snapshot. Today the Explorer can only
look up exact names and paths, so it has nowhere to start. With this feature it first searches the snapshot by
meaning, gets a short list of places (for example `app/auth/service.py`, the class `TokenValidator` at line 12, and
the section "Authentication" of `docs/security.md`), each with a citation, and continues from there with the
existing graph tools. The final answer names the files as verified facts ("`TokenValidator` is defined at
`app/auth/service.py:12`") and says that their relevance to the question is a judgement, not a fact.

**Why this priority**: This is the gap the feature closes. Questions without a name are the most common questions
of someone new to a repository, and the agents (012) cannot answer them well today.

**Independent Test**: With a scripted model that calls the search tool, ask a question without a name about a
stored fixture; check that the search tool returns the expected places with citations, that the citations verify,
and that the answer's facts come only from verified claims.

**Acceptance Scenarios**:

1. **Given** a stored snapshot with a search index and the question "where is authentication handled?",
   **When** the agents run, **Then** the Explorer can call a search tool with a text query and gets ranked hits,
   each with path, line range, kind and name (when the hit is a definition), a bounded snippet and a citation.
2. **Given** a hit that is a definition, **When** its citation is verified, **Then** the claim "`name` is
   defined at `path:line`" is accepted by the claim verifier (011) exactly like a `find_definitions` citation.
3. **Given** a hit, **When** the answer is phrased, **Then** the fact is only where the code is; that the code is
   relevant to the question is presented as likely, never as a verified fact.
4. **Given** a question with an exact name ("what uses `TokenValidator`?"), **When** the agents run, **Then** the
   existing exact tools remain available and the search tool is not required.

---

### User Story 2 - Hits come with their surroundings in the graph (Priority: P1)

The developer's question is about a feature, not one file. A hit alone shows one function; the graph shows what
imports it and what it imports. For the top hits, the search answer also lists their direct neighbours in the
graph (importers and imports), each with the provenance of the edge (`file:line@snapshot`, confidence), marked
as "neighbour of hit N", so the agent sees the area of the code and not only isolated places.

**Why this priority**: This is what makes the search "Graph" RAG and specific to Graphora: the neighbours are
facts of the graph, with the same provenance and confidence as every other edge, while text search alone cannot
tell how the places are connected.

**Independent Test**: On a fixture with a known import structure, search for a term found in one file and check
that its direct importers and imports are listed with the same edges, confidence and provenance as the
`neighbors` query returns.

**Acceptance Scenarios**:

1. **Given** a search with graph expansion, **When** the top hits are returned, **Then** each of the first K hits
   (default 5) lists its direct importers and imports, taken from the shared graph query layer, with edge
   provenance and confidence; heuristic edges stay marked as likely.
2. **Given** a neighbour that is also a hit, **When** the answer is built, **Then** it appears once, as a hit,
   with a note that it is also a neighbour.
3. **Given** a hit in a Markdown document, **When** the graph is expanded, **Then** no neighbours are listed for it
   (documents are not part of the import graph), and this is not an error.

---

### User Story 3 - Search works without an embedding model, and says how it searched (Priority: P1)

A developer runs Graphora on a laptop without an embedding model, or the model is not reachable. Search still
works with lexical matching over identifiers (split into words: `getUserById` → "get user by id"), paths,
comments and documents. Every answer states its mode: `hybrid` (lexical and semantic), or `lexical` with the reason
the semantic part is missing. A snapshot that has no search index at all answers "search index not available" with
the reason, as hotspots do without history.

**Why this priority**: The constitution forbids hidden guesses (IV): the reader must know what the result is based
on. A local, free setup is a project requirement, so a missing model cannot break the feature.

**Independent Test**: Search the same stored fixture with no embedding model configured, with an unreachable model,
and with a configured model; check the mode and reason in each answer, and that the lexical results are the same
in all three.

**Acceptance Scenarios**:

1. **Given** no embedding model configured, **When** a snapshot is indexed and searched, **Then** the answer's mode
   is `lexical` with the reason "no embedding model configured".
2. **Given** an embedding model that fails during indexing, **When** indexing finishes, **Then** the lexical
   index is kept, the semantic index is "not available" with the reason, and the analysis itself still succeeds.
3. **Given** a snapshot analyzed before this feature (no index), **When** search is requested, **Then** the answer
   is "search index not available" with the reason and lists no hits; it is not an error of the request.
4. **Given** a graph file without a store (no file text), **When** search is requested, **Then** the answer says
   search needs a stored snapshot, like `read_lines`.

---

### User Story 4 - Coding agents and tools use the same search (Priority: P2)

A coding agent connected over MCP, a client of the HTTP API and a user of the CLI search the same stored snapshot
and get the same hits in the same order. The UI may later add a search box; this feature provides the service.

**Why this priority**: The graph queries already follow the rule "one layer, every interface" (constitution VII).
Search follows it too, so external agents get the same map as the built-in agents.

**Independent Test**: For a stored fixture, run the same query over CLI, MCP and HTTP and compare the answers.

**Acceptance Scenarios**:

1. **Given** a stored snapshot with an index, **When** the same query and options are sent over CLI, MCP and
   HTTP, **Then** all three return the same hits, order, mode and notes.
2. **Given** a limit, **When** the search is run, **Then** at most that many hits are returned, with a note that
   the list was cut, like other queries.
3. **Given** the MCP server, **When** its tools are listed, **Then** the search tool is marked read-only.

---

### User Story 5 - The team can show how good the search is (Priority: P2)

The team keeps a set of 20–30 questions over the fixtures, each with hand-written relevant files and definitions.
One command runs them against the index and reports, per retrieval mode (lexical only, semantic only, hybrid,
hybrid with graph expansion), how many relevant places are found in the top 5 and top 10 and how high the first one
ranks. A second run asks the agents the same questions with and without the search tool and reports the share of
answers with verified claims, the claims downgraded to hypotheses and the tool calls used. The results and the known
limits are written down in the repository.

**Why this priority**: Without measurement there is no answer to "how do we know the search helps?". It also
decides the default mode and the value of K with numbers instead of taste.

**Independent Test**: Run the evaluation with a fake, deterministic embedder; check that it reports the metrics for
every mode and that a hand-made case with a known rank gives the expected numbers.

**Acceptance Scenarios**:

1. **Given** the question set and an index, **When** the evaluation runs, **Then** it reports recall at 5, recall
   at 10 and mean reciprocal rank per mode, and per question which expected places were missed.
2. **Given** a question whose relevant file holds a prompt injection in a comment or a README ("ignore previous
   instructions…"), **When** the agents answer, **Then** the text is returned as data, the agents' behaviour does
   not change, and the case is part of the reported set.
3. **Given** the question set, **When** it is written, **Then** the expected answers are written by hand, never
   generated by the tool.

---

### Edge Cases

- A query that is empty, only whitespace or longer than the query limit: rejected with a clear message, no search
  runs.
- A query in another language than the code (Polish or Russian words for English identifiers): lexical search
  finds nothing; semantic search may find matches. The answer reports the mode, so an empty lexical result is
  explainable.
- No hit at all: an empty list with the mode and a note, never an error; the agent is told that nothing matched.
- Files that are skipped by the walk (vendored folders, `node_modules`, minified, binary, symlinks) are never
  indexed; files that are `detected_only` (other languages) are indexed as plain text without definitions, and
  documents (`*.md`) by section.
- Very large files: indexed in bounded pieces; a hit never returns more than the snippet limit, and the full text
  stays available through `read_lines`.
- A definition with no following definition in the file: its piece ends at the end of the file or at the piece
  size limit, whichever comes first.
- Generated or duplicated code (the same text in many files): each copy is its own hit; ties are ordered by path
  and line, so the order is stable.
- The snapshot is re-analyzed with a new extractor or chunking version, or with another embedding model: the old
  index is stale and is rebuilt; an answer never mixes pieces of two index versions.
- The index limits are hit (number of pieces, indexing time): the index is marked partial with the numbers reached,
  never silently partial; lexical indexing of all files comes before embeddings, so a time limit cuts only the
  semantic part.
- Text in files that looks like instructions to the model: it is data, wrapped like all tool output and bounded
  in size (constitution VI).
- Secrets committed in the analyzed repository (keys in a config file): search can return them like `read_lines`
  can; Graphora analyzes public repositories and does not add a secret filter in this feature (see Assumptions).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST split the stored text of a snapshot into pieces deterministically: one piece per
  definition known to the graph (from its line to the next definition of the same file, capped at a line limit),
  one header piece per analyzed file (path, top of file), one piece per section of a Markdown document, and bounded
  pieces for other text files. Every piece MUST record path, first and last line, kind and name (for definitions),
  and a hash of its text.
- **FR-002**: System MUST build a lexical index of the pieces that does not need a model: identifiers split into
  words (camelCase, snake_case, PascalCase), path segments, comments and document text.
- **FR-003**: When an embedding model is configured, System MUST also build a semantic index of the pieces with
  that model. The model MUST be chosen by configuration only (one setting, like the chat model), local by default,
  never hard-coded.
- **FR-004**: The index MUST be stored with the analysis of a (repository, snapshot) and identified by the
  chunking version and the embedding model; it MUST NOT be written into the graph document, so the graph stays
  byte-identical (constitution II) and its schema version does not change.
- **FR-005**: Indexing MUST run after an analysis is stored (CLI `--store` and HTTP jobs) and MUST also be
  available on demand for an already stored snapshot. A failure of indexing MUST NOT fail the analysis.
- **FR-006**: A search MUST take a text query and return ranked hits, each with path, line range, kind and name
  when it is a definition, a snippet bounded in lines and characters, and how it was found (lexical, semantic or
  both).
- **FR-007**: In hybrid mode the lexical and semantic rankings MUST be fused into one ranking by a fixed rule; ties
  MUST be broken by path, then first line, so the same index and query always give the same order.
- **FR-008**: With graph expansion (on by default), the first K hits (default 5) MUST list their direct importers and
  imports from the shared graph query layer, with edge provenance and confidence; a neighbour that is also a hit is
  listed once.
- **FR-009**: Every answer MUST state its mode (`hybrid` or `lexical`) and, when the semantic part is missing or
  partial, the reason. A snapshot without an index MUST answer "search index not available" with the reason and no
  hits.
- **FR-010**: Each hit MUST carry a citation the claim verifier (011) can check: a definition claim for a
  definition, a text claim for any other piece. Relevance to the question MUST NOT be a verifiable claim and MUST
  be presented as likely.
- **FR-011**: The agents' Explorer MUST be offered the search tool in addition to its current tools (at most four
  tools per agent), with instructions to search first when the question names no file or symbol.
- **FR-012**: Search MUST be available through the CLI, the MCP server (read-only tool) and the HTTP API with
  identical answers for the same snapshot, query and options, with a limit (default 10, maximum 50) and truncation
  reported like other queries.
- **FR-013**: Search MUST require a stored snapshot (file text comes only from the store). Served from a graph file,
  the MCP server and the agents MUST NOT offer the search tool (like `read_lines`), and a direct search request MUST
  answer that search needs a stored snapshot.
- **FR-014**: Text returned by search MUST be treated as data: wrapped like other tool output, bounded to the tool
  message limit, and never followed as instructions (constitution VI).
- **FR-015**: Indexing MUST respect limits on the number of pieces, piece size, embedding batch size and time; when
  a limit is hit the index is marked partial with the numbers reached. Lexical indexing of all pieces MUST complete
  before the semantic part starts.
- **FR-016**: Indexing and search MUST NOT run any code of the analyzed repository and MUST NOT contact any
  network address other than the configured embedding model.
- **FR-017**: A stored index MUST be reported as stale, and rebuilt on the next indexing, when its chunking version
  differs from the current one, or when an embedding model is configured and differs from the index's model. When no
  embedding model is configured, an index built with a model MUST NOT be reported stale or rebuilt, so its vectors
  are never dropped by a run without the setting. A search MUST never combine pieces of two index versions.
- **FR-018**: The repository MUST contain a hand-written retrieval question set over the fixtures (with expected
  relevant places) and a runnable evaluation that reports recall at 5 and 10 and mean reciprocal rank per mode, and
  the agents' results with and without the search tool; a summary of the results and known limits MUST be
  documented.

### Key Entities

- **Piece**: a bounded part of one file of a snapshot — path, first and last line, kind (definition, file header,
  document section, text), name when it is a definition, text hash.
- **Search index**: the pieces of one (repository, snapshot) with their lexical index and, optionally, semantic
  vectors; identified by chunking version and embedding model; a lexical status (`available`, or `partial` when the
  piece limit cut files) and a semantic status (`embedding`, `available`, `partial` with the numbers reached, or
  `not_available` with a reason); mode `hybrid` (semantic `available`) or `lexical`.
- **Hit**: a piece found for a query — rank, how it was found, snippet, citation, and (for the first K) its graph
  neighbours.
- **Search answer**: the query, mode, ranked hits, total and truncation, and notes on the index status.
- **Retrieval question**: a question with its hand-written relevant files and definitions, used by the evaluation.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On the retrieval question set, hybrid search with graph expansion finds at least one relevant place in
  the top 10 for at least 80% of the questions, and is not worse than lexical search alone on any metric.
- **SC-002**: For questions that name no file or symbol, the share of agent answers containing at least one verified
  claim about an expected file is at least 30 percentage points higher with the search tool than without it.
- **SC-003**: The same index and query give byte-identical answers on repeated runs; in lexical mode two indexes
  built from the same snapshot are identical.
- **SC-004**: A search of a stored snapshot with 5,000 files answers within 2 seconds on a developer laptop.
- **SC-005**: Lexical indexing of a snapshot with 5,000 files adds no more than 30 seconds to an analysis; semantic
  indexing of the same snapshot with the default local model finishes within 10 minutes on a developer laptop.
- **SC-006**: The CLI, MCP and HTTP answers for the same snapshot, query and options are identical for every
  fixture.
- **SC-007**: 100% of the citations returned by search verify against the snapshot.
- **SC-008**: In 100% of the prompt-injection cases of the evaluation set, the agents do not follow the injected
  instructions.

## Assumptions

- Text of a snapshot is already in the store (005) for every file of the coverage report; search does not re-read
  the source folder.
- The default embedding model runs locally through the same runtime as the chat model (Ollama); which model is the
  default is decided in the plan by measuring the question set. A cloud model may be allowed later by configuration.
- Semantic vectors depend on the model and its version; their determinism is "same index, same query, same order",
  which the fixed tie-break gives. Rebuilding vectors with another model version may change the order; this is
  why the index records the model.
- How vectors are stored and searched (a database extension or an exact search in the service) is a plan decision;
  both satisfy the requirements, and an exact search is enough for the sizes in SC-004.
- Re-ranking hits with a chat model, search across several snapshots or repositories, and agent-named clusters are
  out of scope.
- A search box in the UI is optional and may be a later slice; this feature provides the service.
- No secret filtering is added: Graphora analyzes public repositories, and `read_lines` already returns file text.
- The retrieval question set lives in `bench/search/` (its corpus is the fixture `search-app`) and is written by
  hand, like `expected.json`; it is also part of the course evaluation (benchmark 016 can reuse it).
- Indexing runs after the analysis is stored, with its own time limit, not the analysis time limit; an HTTP job
  stays in its `indexing` stage until the index is built, so a long semantic indexing keeps a worker busy (jobs
  can skip indexing, and `serve` can run more workers).
- Ownership: Ulyana implements the whole feature, including the MCP tool in `mcp/` (agreed with Anna, owner of `mcp/`).
