# Contract: backend additions of 019

## Query layer

```python
queries.components(ix: GraphIndex, *, include_type_only: bool = True) -> Answer
queries.cycles(ix, *, include_type_only=True, limit=None, level="file") -> Answer   # each file-level group gains `suggested_cut`
```

How components are made (022, 023):
- files belong to the nearest project: the top, or a folder with `pyproject.toml`, `setup.cfg`, `setup.py`,
  `package.json` or a `*.csproj`;
- each project's test files form one component `<project>/tests`;
- the other files follow the folders: a folder of 40 or fewer of them is one component named by the deepest folder
  holding them all; a bigger folder (and always the top of the analyzed folder) is opened into its subfolders of 5 or
  more files (3 at the top), and its own files with the smaller subfolders form one component named by the folder (`.` at the top);
- a folder with nothing to open is one component up to 150 files; above that it is split by Louvain (fixed seed)
  into communities of 5 or more files plus one for the rest, named by the folder with ` · N`.

`components` answer (`results.dumps`, abbreviated):

```json
{
  "question": "components",
  "snapshot": "content:…",
  "target": null,
  "options": {"include_type_only": true},
  "total": 3,
  "truncated": false,
  "components": [
    {"id": "component:1", "name": "src/auth", "files": ["file:src/auth/service.py", "…"], "file_count": 4, "has_cycle": true, "unresolved": 0}
  ],
  "links": [
    {"source": "component:1", "target": "component:2", "imports": 6, "heuristic": 0, "http": 0, "in_cycle": true}
  ],
  "completeness": {"unresolved_imports": 0, "not_analyzed_files": 0, "files_with_errors": 0}
}
```

`unresolved` counts the imports of a component's files that point nowhere (unresolved edges, type-only ones only
with `include_type_only`); the UI shows it so a component without links says why.
`http` counts the routes that files of the source component call in the target one (`http_call` edges, one per
route however many calls reach it). Calls to other hosts are never recorded (015 FR-009), so they are not counted.

`cycles` group with a cut:

```json
{
  "files": ["file:loop/a.py", "file:loop/b.py", "file:loop/c.py"],
  "cycle": [ {"source": "file:loop/a.py", "target": "file:loop/b.py", "…": "…"} ],
  "type_only": false,
  "confidence": "resolved",
  "suggested_cut": {"method": "exact", "links": [ {"source": "file:loop/c.py", "target": "file:loop/a.py", "edges": ["…"]} ]}
}
```

Text rendering adds one line per group: `suggested cut (exact): loop/c.py:3 → loop/a.py`.

## CLI

`graphora query <graph> components [--no-type-only] [--format json|text]` (no target, no `--limit`). `cycles` output
gains the suggested cut line / field.

## MCP

New tool `components(include_type_only: bool = True)`, read-only, description in `DESCRIPTIONS`. `cycles` results gain
`suggested_cut`. Structured content equals the CLI JSON.

## HTTP

| Route | Parameters | Body |
|---|---|---|
| `GET /api/v1/components` | `repository`, `snapshot`, `include_type_only` | = `graphora query … components --format json` |
| `GET /api/v1/cycles` (018) | unchanged | now includes `suggested_cut` |
| `GET /api/v1/files` | `repository`, `snapshot` | `{"repository", "snapshot", "files": [{"path", "has_text", "line_count"}]}` sorted by path |
| `GET /api/v1/info` | none | `{"version", "ask": {"enabled", "model"}, "jobs": {"enabled", "limits"}, "mcp_tools": [{"name", "description"}]}` |

Errors as 018: 400 parameters, 404 missing repository/snapshot, 409 `stale`.

## Serving the UI

- `graphora serve --ui DIR`; default `$GRAPHORA_UI_DIR`, else `<repository>/frontend/dist` if it exists.
- With a UI: `GET /` and any `GET` outside `/api/` → a file of DIR if it exists, else `DIR/index.html` (200).
  Responses for UI files carry `Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self'
  'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self'`.
- `/api/...` unknown paths: JSON 404 `no such endpoint`, as before.
- Without a UI: unchanged behaviour (`GET /` → JSON 404).
