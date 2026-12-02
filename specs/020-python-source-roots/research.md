# Research: Python Source Roots

## R1. What marks a project, and where its roots are

**Decision**: a folder holding `pyproject.toml`, `setup.cfg` or `setup.py` is a project; the top of the analyzed
folder is always a project too. Roots, in lookup order:

1. folders named by packaging settings that exist in the tree:
   - setuptools `[tool.setuptools] package-dir = {"" = "lib"}` → `lib`;
   - `[tool.setuptools.packages.find] where = ["lib"]` → `lib`;
   - `setup.cfg` `[options] package_dir = =lib` and `[options.packages.find] where = lib` → `lib`;
   - hatch `[tool.hatch.build.targets.wheel] packages = ["src/graphora"]` → the parent of each entry (`src`);
   - poetry `packages = [{ include = "foo", from = "lib" }]` → `lib`;
2. `src/` when it exists;
3. the project folder itself.

Duplicates keep their first place.

**Rationale**: this is how build backends and `pip install -e` place packages on `sys.path`; `src/` before the
folder is the src-layout convention and makes tests import the installed package, not a stray copy.

**Alternatives considered**: only the folder and `src/` (misses `lib/` layouts); reading `setup.py` arguments
(code, forbidden by constitution I).

Today's order at the top was `""` before `src`. No existing fixture has a module under both, so the golden files do
not change (checked: `py-src-layout` has `src/app` only).

## R2. Which project a file belongs to

**Decision**: the nearest project folder that contains the file. Files of a nested project are not part of the
outer project's module index.

**Rationale**: matches how tools treat nested projects (each has its own environment); it keeps `fixtures/repos/*`
and `services/*` apart.

## R3. Lookup order for an absolute import

**Decision**:

1. The roots of the file's project, in R1 order → `resolved`.
2. The roots of its declared local dependencies (R4), in declaration order → `resolved`.
3. If another project defines the module → `unresolved` `other_project`.
4. The ancestor folders of the file, nearest first, strictly below its project folder: the first folder that holds
   the top-level name (`<folder>/<top>.py`, `<folder>/<top>.pyi` or `<folder>/<top>/`) is used as a root.
   - If the module is there → `heuristic` `nearest_root`.
   - If not → `unresolved` `not_found`; the lookup stops.
5. Otherwise as today: a name defined somewhere in the repository → `unresolved` `not_found`; else external
   (stdlib or third-party).

**Rationale**:
- Steps 1–2 are what Python does with the project installed and its declared path dependencies installed.
- Step 3 refuses to guess across projects (constitution IV).
- Step 4 reproduces "a script run from the folder above its package", the usual way unpackaged code is run, and
  says it is a guess.
- Stopping below the project folder means step 4 never crosses into another project or the top project's other
  folders.

**Alternatives considered**:
- Any ancestor up to the top. Then `fixtures/repos/a/repo/x.py` could resolve `app` from the top project's `app/`.
  Rejected.
- Heuristic links to any other project defining the module. Rejected by the user in favour of declared
  dependencies.

## R4. Local dependencies

**Decision**: read from the project's `pyproject.toml` only:

- PEP 508 strings in `[project] dependencies`, `[project.optional-dependencies]` and `[dependency-groups]` of the
  form `name @ file:<relative path>`;
- `[tool.uv.sources] name = { path = "<relative>" }`;
- `[tool.uv.sources] name = { workspace = true }`, matched by the normalized `[project] name` of a project listed
  in `[tool.uv.workspace] members`. The members are globs relative to the workspace root, which is the nearest
  ancestor project with `[tool.uv.workspace]`;
- `[tool.poetry.dependencies]` and `[tool.poetry.group.*.dependencies]` entries `{ path = "<relative>" }`.

The path is joined to the project folder and normalized. A path that leaves the analyzed folder, or names a folder
that is not a project, is ignored. Order: as written in the file, duplicates dropped.

**Rationale**: these are the forms uv, pip and poetry install from the repository. Names are normalized as
PEP 503 (lowercase, runs of `-_.` → `-`).

**Alternatives considered**: `requirements*.txt` `-e ../x` lines. Left out: they are not tied to one project file.

## R5. Relative imports

**Decision**: the package of a file is its path relative to the root of its project that contains it (the first
root in R1 order that contains it). `from .. import x` going above that root is `relative_beyond_top`, as going
above the repository is today. The resulting dotted name is looked up in that same root only.

**Rationale**: Python computes relative imports from `__package__`, which comes from the root the module was
imported from. Today a nested file such as `backend/src/graphora/x.py` happens to work only because every folder
name is an identifier; with hyphens (`py-cycles`) it fails.

## R6. Reading project files safely

**Decision**:
- `tomllib.loads` and `configparser.ConfigParser(interpolation=None).read_string` on the bytes already read by the
  walk, decoded as UTF-8.
- A file that cannot be parsed still marks its folder as a project with only the default roots and no
  dependencies. It is listed in the analysis warnings and gets the `parse_error` coverage flag, as broken
  `tsconfig.json` files do.
- Unknown keys and types that do not match are ignored.

## R7. Format and versions

**Decision**:
- Schema version 10.
- `other_project` added to the unresolved reasons, `nearest_root` to the heuristic reasons. A heuristic
  `nearest_root` edge targets a `file:`.
- `python-resolver` 0.4.0, with its lock entry in `tests/unit/extractor_versions.json`.
- `frontend/src/api/graph.gen.ts` regenerated with `npm run gen:types`.
- Stored analyses of schema 9 are not reused and are reported as `stale` by the UI (019).
