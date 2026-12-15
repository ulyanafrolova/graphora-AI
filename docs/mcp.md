# Graphora MCP: give a coding agent the dependency graph

Graphora serves its graph questions as [MCP](https://modelcontextprotocol.io) tools. A coding agent such as
Claude Code or Cursor then asks "what depends on this file?" and gets the computed answer, with `file:line` for
every link, instead of searching the repository file by file.

- The server speaks MCP over standard input/output. The agent starts it; nothing listens on the network.
- Every tool is read-only. Analyzed code is never executed.
- One server serves one snapshot (one commit), so answers are reproducible.

## 1. Build a graph

```
cd backend && uv sync
uv run graphora analyze /path/to/project --out /tmp/project.json
```

or, with the store (`make db`, `export GRAPHORA_DATABASE_URL=postgresql://graphora:graphora@127.0.0.1:5432/graphora`):

```
uv run graphora analyze /path/to/project --store      # prints the repository name and the snapshot id
```

## 2. Connect an agent

Graph-file mode (no database):

```
claude mcp add graphora -- uv run --directory /path/to/graphora/backend graphora mcp --graph /tmp/project.json
```

Store mode (adds `read_lines`, the stored source text):

```
claude mcp add graphora -e GRAPHORA_DATABASE_URL=<database url> -- \
  uv run --directory /path/to/graphora/backend graphora mcp --repository <name> --snapshot <id>
```

Cursor, `.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "graphora": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/graphora/backend", "graphora", "mcp", "--graph", "/tmp/project.json"]
    }
  }
}
```

The web UI (`MCP for agents`) shows the same snippets filled in for the open snapshot. Replace the placeholders
with your own paths; never put real credentials into a shared file.

## 3. Tools

| Tool | Answers |
|---|---|
| `graph_overview` | What the graph covers: languages, files analyzed / detected only, nodes, links, unresolved imports |
| `find_definitions(name)` | Where a class, function, method, interface or type is defined: file and line |
| `dependencies(target)` | What a file imports, with the import lines; unresolved imports listed apart |
| `dependents(target, symbol?)` | Which files import a file or package, optionally only one imported name |
| `impact(target, max_depth?)` | Every file that depends on a file directly or through others, nearest first, each with its chain of imports |
| `change_impact(targets)` | The same for a set of changed files in one call, plus the test files to run |
| `neighbors(target)` | A file's imports and importers in one answer |
| `cycles()` | Groups of files that import each other in a loop, with an example cycle and a suggested cut |
| `key_files()` | The files most depended on |
| `hotspots()` | Files that change often and are depended on by many (needs git history) |
| `components()` | Groups of files following the project's folders, and the links between the groups |
| `projects()` | C# projects, solutions and packages |
| `read_lines(path, start, end)` | Store mode only: numbered source lines as stored for the snapshot |

Every answer comes as text and as structured JSON. Links carry `file:line`, a confidence (`resolved` = written in
code, `heuristic` = likely) and a completeness note that counts the imports that could not be resolved. Text read
from files is marked as data, not instructions.

## 4. Why not just grep?

Grep finds lines; a dependency question needs the lines *resolved* (which file does `from ..auth import x` mean?)
and often followed through several files. In the benchmark of `bench/mcp-vs-grep` the same local model answered
the same 12 questions with both tool sets; see `docs/autonomous-session/BENCHMARK_REPORT.md` for the measured
difference and its limits.
