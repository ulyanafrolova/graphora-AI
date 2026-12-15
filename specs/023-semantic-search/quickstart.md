# Quickstart: Semantic Search

Validation scenarios for 023. Commands run from `backend/`. Contracts: [interfaces.md](contracts/interfaces.md);
entities: [data-model.md](data-model.md).

## Prerequisites

```
uv sync
make -C .. db
export GRAPHORA_DATABASE_URL=postgresql://graphora:graphora@127.0.0.1:5432/graphora
export GRAPHORA_TEST_DATABASE_URL=postgresql://graphora:graphora@127.0.0.1:5432/graphora_test
# for the semantic part only:
ollama pull bge-m3
```

## 1. Lexical only (no model), US3

```
unset GRAPHORA_EMBED_MODEL
uv run graphora analyze ../fixtures/repos/search-app/repo --store
uv run graphora search "where are passwords hashed" --repository <name> --snapshot <id>
```

Expected:
- the index line says `lexical: semantic search not available: no_model`;
- `app/auth/passwords.py` `hash_password` is in the top 3, with a definition citation and its importers;
- running the search twice gives the same bytes (`--format json | shasum`).

## 2. Hybrid, US1 and US2

```
uv run graphora index --repository <name> --snapshot <id> --embed-model ollama:bge-m3
uv run graphora search "gdzie hashowane są hasła" --repository <name> --snapshot <id>
```

Expected:
- mode `hybrid`;
- the Polish query ("where are passwords hashed") puts `hash_password` first as a `semantic` hit; the lexical mode
  alone finds nothing (no word of the query is in the code);
- the first file hits list their neighbours with line and confidence.

## 3. Agents use the search

```
uv run graphora ask "Where is authentication handled?" --repository <name> --snapshot <id> --trace -
```

Expected:
- the trace shows the Explorer calling `search_code` first;
- the answer's facts are verified definition or dependency claims;
- relevance is phrased as likely.

## 4. Same answer everywhere, US4

```
uv run graphora search "retry" --repository <name> --snapshot <id> --format json > cli.json
curl -s 'localhost:8000/api/v1/search?repository=<name>&snapshot=<id>&q=retry' > http.json
cmp cli.json http.json
```

The MCP check is automated in `tests/integration` (structured content of `search_code`).

## 5. No index and stale index

- Search a snapshot stored before 023, or one analyzed with `--no-index`: `status: not_available` and a reason, exit
  code 0, no hits.
- Index with one model, then search with `GRAPHORA_EMBED_MODEL` set to another: the answer is still produced with the
  index's model and carries the note `index is stale: built with …`.
- Unset `GRAPHORA_EMBED_MODEL` and run `analyze --store` on the same source again: the analysis is reused, the
  hybrid index is **not** stale and keeps its vectors (FR-017).
- Stop Ollama and index again: the index is `lexical` with `model_unavailable: cannot connect`, and the analysis
  succeeds.

## 6. Evaluation, US5

```
uv run graphora eval-search --questions ../bench/search/questions.json --repository <name> --snapshot <id>
GRAPHORA_EMBED_MODEL=ollama:bge-m3 uv run graphora eval-search ... --agents
```

Expected:
- a table of recall@5, recall@10 and MRR per mode, and the misses per question;
- with `--agents`, verified-answer shares with and without `search_code` and the injection results.

Record the numbers in `docs/evaluation/search.md`.

## 7. Tests

```
uv run pytest -m "not db and not llm and not slow" -k search
uv run pytest -m db -k search
uv run pytest -m slow -k search
GRAPHORA_TEST_EMBED_MODEL=ollama:bge-m3 uv run pytest -m llm -k search
```
