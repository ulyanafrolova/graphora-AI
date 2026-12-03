# Contract: graph format v10

Only the edge reasons change; every other field is as in v9.

| Confidence | Reasons in v9 | Added in v10 |
|---|---|---|
| `unresolved` | `not_found`, `relative_beyond_top`, `namespace_package`, `dynamic`, `workspace_package`, `not_referenced`, `no_types`, `ambiguous`, `msbuild_property`, `not_csharp` | `other_project` |
| `heuristic` | `namespace_spread`, `partial_type`, `package_prefix`, `msbuild_condition`, `http_route` | `nearest_root` |

- `other_project`: a Python import whose module only another project of the repository defines, and the importing
  project does not declare that project as a local dependency. Target `unresolved:python:<dotted>`.
- `nearest_root`: a Python import found from an ancestor folder of the importing file, strictly below the folder
  of its project. Target `file:<path>`. Written by `python-adapter@…` like every Python import edge.

`schema_version` is `10`. Loaders reject other versions with the existing message; stored analyses of v9 are not
reused and are reported as made by an older version.
