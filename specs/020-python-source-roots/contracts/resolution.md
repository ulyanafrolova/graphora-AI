# Contract: Python import resolution (python-resolver 0.4.0)

Input: the analyzed paths and the bytes of every `pyproject.toml`, `setup.cfg` and `setup.py` the walk kept.

## Projects

- The top of the analyzed folder, and every folder holding `pyproject.toml`, `setup.cfg` or `setup.py`.
- A file's project: the nearest that contains it.
- Roots, in order:
  1. folders from packaging settings;
  2. `<project>/src` when it exists;
  3. `<project>`.

  See research R1.
- Local dependencies: research R4.

## Absolute imports (`import a.b`, `from a.b import c`)

| Step | Where | Result |
|---|---|---|
| 1 | roots of the file's project | `resolved` |
| 2 | roots of its declared local dependencies, in order | `resolved` |
| 3 | some other project defines it | `unresolved` `other_project` |
| 4 | the nearest ancestor folder below the project folder that holds the top-level name | `heuristic` `nearest_root`, or `unresolved` `not_found` if the module is missing there |
| 5 | none of the above | as in 0.3.0: `unresolved` `not_found` for a name defined somewhere in the repository, else external |

`from a.b import c` tries the module `a.b.c` first, then `a.b`, in each root, as in 0.3.0. Namespace packages
behave as in 0.3.0, per root.

## Relative imports

The package of a file is its path below the first root of its project that contains it. Going above that root
gives `relative_beyond_top`. The result is looked up in that root only.

## Unchanged

Dynamic imports, standard library and third-party classification, symbols and aliases on edges, edge order and
ids.
