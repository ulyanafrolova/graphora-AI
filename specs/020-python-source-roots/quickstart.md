# Quickstart: Python Source Roots

```
cd backend
uv run pytest tests/unit/test_pyprojects.py tests/unit/test_python_resolve.py -q
uv run pytest tests/golden -q                              # py-nested-roots + all existing fixtures unchanged
uv run graphora analyze ../fixtures/repos/py-nested-roots/repo --out /tmp/nested.json
uv run graphora analyze .. --no-history --out /tmp/self.json   # Graphora itself
python3 -c "import json; d=json.load(open('/tmp/self.json')); e=[x for x in d['edges'] if x['source'].startswith('file:backend/src/graphora/') and x['target'].startswith('file:backend/')]; print(len(e))"
```

Expected:
- `py-nested-roots` matches its hand-written `expected.json`.
- On Graphora, `backend/src/graphora` has file-to-file edges again (0 before). The `py-*` fixtures inside it get
  `heuristic` `nearest_root` edges.

Web UI: analyze Graphora again through Import (the stored v9 analysis shows "Analyze again"); the `backend`
component shows links and its "imports not resolved" note drops to the pytest helpers.
