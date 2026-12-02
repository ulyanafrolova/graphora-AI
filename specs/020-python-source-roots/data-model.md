# Data Model: Python Source Roots

## PyProject (resolver input, not stored)

| Field | Type | Notes |
|---|---|---|
| `path` | str | Project folder relative to the analyzed root; `""` for the top. |
| `roots` | tuple[str, ...] | Source roots in lookup order (research R1); always ends with `path`. |
| `name` | str \| None | Normalized `[project] name` (PEP 503), for workspace matching. |
| `dependencies` | tuple[str, ...] | Paths of the projects declared as local dependencies, in declaration order (R4). |
| `workspace` | tuple[str, ...] | Member globs of `[tool.uv.workspace]`, relative to `path`. |

`PyProjects` holds all projects keyed by path. It also holds the files that could not be parsed (`invalid`), and
answers `owner(file) -> PyProject`, which returns the nearest containing project.

## RootIndex (one per root)

| Field | Type | Notes |
|---|---|---|
| `root` | str | Folder path. |
| `modules` | dict[str, str] | Dotted name → file path. `.py` is preferred over `.pyi`. Only files whose owner is the root's project. |
| `namespaces` | frozenset[str] | Dotted folders without `__init__` (as today). |
| `tops` | frozenset[str] | Top-level names available in the root, for the ancestor lookup. |

## Target (resolver output)

Today: `node_id`, `symbol`, `reason`. New field `confidence`: `"resolved" | "heuristic" | "unresolved"`. When it is
not given, it is derived from `reason` as today: no reason means `resolved`, a reason means `unresolved`.
`graph/build.py` writes `Edge.confidence` from it.

## Edge reasons (graph format v10)

- unresolved: `… , other_project`. The module exists only in a project the importing project does not declare.
- heuristic: `… , nearest_root`. Found from an ancestor folder of the importing file, below its project folder.
  The target is always `file:`.
