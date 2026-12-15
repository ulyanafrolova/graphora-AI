# Data Model: Semantic Search

## Piece

One bounded part of one stored file (research R2).

| Field | Type | Rules |
|---|---|---|
| `ord` | int ≥ 0 | Position in the fixed order: path, first line, kind, name |
| `path` | str | Repository-relative path, stored text exists |
| `start_line`, `end_line` | int ≥ 1 | Inclusive; `end_line ≥ start_line`; `end_line − start_line < 200` (80 for sections, 40 for headers and windows). A header piece of an empty or path-only file has `start_line = end_line = 1`, and `empty = true` |
| `kind` | `header` \| `definition` \| `section` \| `text` | `definition` only for analyzed files |
| `name` | str \| null | The definition name (`Class.method` as in the graph), or the heading text of a section; null for `header` and `text` |
| `definition_line` | int \| null | For `definition`: the line of the `Definition` in the graph (= `start_line`) |
| `terms` | str | Sorted `term:count` pairs with field weights applied (research R4) |
| `text_sha256` | str | sha256 of `path`, first line and the piece's lines, joined with `\n` (unique per piece) |
| `vector` | float32[d] \| null | L2-normalised; null when not embedded |

## SearchIndex

One per (repository, snapshot).

| Field | Type | Rules |
|---|---|---|
| `repository`, `snapshot` | str | Key, references `analyses` (cascade on delete) |
| `chunker` | str | `chunker@1.0.0` |
| `embed_model` | str | `provider:model`, or empty for lexical only |
| `generation` | str | `graph_sha256` of the analysis the index was built from |
| `dimensions` | int \| null | Set when the first vector is written |
| `pieces` | int | Number of pieces |
| `embedded` | int | Pieces with a vector, `0 ≤ embedded ≤ pieces` |
| `lexical` | `available` \| `partial` | `partial` only when the piece limit cut the files (with `limit`) |
| `semantic` | `embedding` \| `available` \| `partial` \| `not_available` | See the state rules below |
| `reason` | str \| null | Why `semantic` is not `available`: `no_model`, `model_unavailable: …`, `time_limit`, `piece_limit`, `stopped`, `error: …`; null while `embedding` and when `available` |
| `files_indexed`, `files_skipped` | int | Files cut by the piece limit or lock files |

**Mode** (derived, not stored): `hybrid` if `semantic = available`, else `lexical`.

**Stale** (derived): `chunker ≠ current chunker`, or (an embedding model is configured and
`embed_model ≠ that model`). An unset setting never makes an index stale (FR-017).

### Semantic state rules

```
(no model set) ─────────────────────────────▶ not_available (no_model)
(model set) ─▶ embedding ─┬─ all pieces ────▶ available
                          ├─ time limit ────▶ partial (time_limit) if embedded > 0, else not_available (time_limit)
                          ├─ runner stop ───▶ partial (stopped) if embedded > 0, else not_available (stopped)
                          └─ model error ───▶ not_available (model_unavailable: … | error: …)
```

- Only `available` makes the mode `hybrid`.
- `embedding` is stored while vectors are being written. A search then runs lexically, with the note
  `semantic index is being built`.
- `graphora index` rebuilds from scratch: the old pieces are deleted in the same transaction.

## Store tables (additive, store version stays 1)

```sql
CREATE TABLE IF NOT EXISTS search_indexes (
    repository text NOT NULL, snapshot text NOT NULL,
    generation text NOT NULL, chunker text NOT NULL, embed_model text NOT NULL, dimensions int NULL,
    pieces int NOT NULL, embedded int NOT NULL,
    lexical text NOT NULL, semantic text NOT NULL, reason text NULL,
    files_indexed int NOT NULL, files_skipped int NOT NULL,
    PRIMARY KEY (repository, snapshot),
    FOREIGN KEY (repository, snapshot) REFERENCES analyses ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS search_pieces (
    repository text NOT NULL, snapshot text NOT NULL, ord int NOT NULL,
    path text NOT NULL, start_line int NOT NULL, end_line int NOT NULL,
    kind text NOT NULL, name text NULL, definition_line int NULL, empty boolean NOT NULL,
    terms text NOT NULL, text_sha256 text NOT NULL,
    vector bytea NULL,
    PRIMARY KEY (repository, snapshot, ord),
    FOREIGN KEY (repository, snapshot) REFERENCES search_indexes ON DELETE CASCADE
);
```

## Hit

| Field | Type | Rules |
|---|---|---|
| `rank` | int ≥ 1 | After fusion and tie-break (research R7) |
| `path`, `start_line`, `end_line`, `kind`, `name` | | From the piece |
| `found` | `lexical` \| `semantic` \| `both` | |
| `score` | float | Fused score, rounded to 9 decimals; for information, never a fact |
| `matched` | list[str] | Query terms found in the piece, sorted |
| `snippet` | list[{`n`, `text`}] | At most 8 lines. For a definition: from its line; otherwise: around the anchor. Each line is at most 200 characters |
| `citation` | Claim \| null | `definition` or `mention` claim (research R3); null when the piece has no anchor |
| `neighbors` | {`incoming`, `outgoing`} \| null | First K = 5 hits in analyzed files (not document sections). Up to 5 files each (external packages are left out): `{path, line, confidence, also_hit?}` with a `dependency` claim |

## SearchAnswer

| Field | Type | Rules |
|---|---|---|
| `snapshot`, `repository` | str | |
| `query` | str | 1–500 characters after trimming; not empty |
| `options` | {`limit`, `expand`} | `limit` 1–50, default 10; `expand` default true |
| `mode` | `hybrid` \| `lexical` | |
| `status` | `available` \| `not_available` | `not_available` when there is no index; then `hits` is empty and `reason` is set |
| `notes` | list[str] | Sorted, fixed texts. For example: `semantic search not available: no_model`, `semantic index is being built`, `index is stale: built with …`, `index is partial: …`, `query terms not in the index: …` |
| `total` | int | Hits before the limit (lexical or semantic match) |
| `truncated` | bool | `total > limit` |
| `hits` | list[Hit] | |

Rendering: `search/results.py`.
- `render_text` gives the CLI and agent text. Snippets are wrapped as data, like `read_lines`.
- `dumps` gives canonical JSON for the CLI `--format json`, MCP structured content and HTTP.

## RetrievalQuestion (evaluation)

`bench/search/questions.json`, written by hand:

```json
{"corpus": "search-app", "questions": [
  {"id": "q01", "question": "where are passwords hashed?", "kind": "no_name",
   "relevant": [{"path": "app/auth/passwords.py", "name": "hash_password"}]},
  {"id": "q21", "question": "...", "kind": "injection", "relevant": [{"path": "docs/setup.md"}]}
]}
```

- `kind`: `no_name` | `named` | `other_language` | `document` | `injection`.
- A question counts as found at k when any relevant `{path, name?}` matches a hit in the top k. A hit matches when
  the path is equal and either no name is given or the names are equal.
