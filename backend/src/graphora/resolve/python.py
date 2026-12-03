"""Rule-based Python import resolution (data-model.md § Resolution). Anything the rules cannot prove is unresolved.

Absolute imports are looked up per project (specs/020-python-source-roots contracts/resolution.md): the roots of
the importing file's project, then its declared local dependencies, then a module of another project is
`other_project`, then the nearest ancestor folder below the project that holds the name is `heuristic`.
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass, field
from importlib import resources

from graphora.adapters.python.extract import ImportRecord
from graphora.resolve.pyprojects import PyProject, PyProjects, read_projects

RESOLVER_VERSION = "0.4.0"  # 0.4.0: source roots per Python project (020)
STDLIB_VERSION = "3.14.0"
_SUFFIX_RANK = {".py": 0, ".pyi": 1}


def _load_stdlib() -> frozenset[str]:
    text = resources.files("graphora.resolve").joinpath("data/stdlib_modules.txt").read_text(encoding="utf-8")
    return frozenset(line.strip() for line in text.splitlines() if line.strip() and not line.startswith("#"))


STDLIB = _load_stdlib()


@dataclass(frozen=True)
class Target:
    """Where one imported name points: a node id plus the edge's symbol and, if not resolved, its reason."""

    node_id: str
    symbol: str | None
    reason: str | None = None
    confidence: str | None = None  # left out: "unresolved" with a reason, "resolved" without

    def __post_init__(self) -> None:
        if self.confidence is None:
            object.__setattr__(self, "confidence", "unresolved" if self.reason else "resolved")

    @property
    def kind(self) -> str:
        return self.node_id.split(":", 1)[0]


@dataclass(frozen=True)
class RootIndex:
    """The modules importable from one folder."""

    modules: dict[str, str]
    namespaces: frozenset[str]
    tops: frozenset[str]


def _split(path: str) -> tuple[list[str], str] | None:
    for suffix in _SUFFIX_RANK:
        if path.endswith(suffix):
            return path[: -len(suffix)].split("/"), suffix
    return None


def _root_index(root: str, paths: list[str]) -> RootIndex:
    candidates: dict[str, tuple[int, str]] = {}
    dirs: set[str] = set()
    packages: set[str] = set()
    for path in paths:
        split = _split(path[len(root) + 1 :] if root else path)
        if split is None:
            continue
        parts, suffix = split
        dir_parts = parts[:-1]
        if parts[-1] == "__init__":
            parts = parts[:-1]
            if parts and all(p.isidentifier() for p in parts):
                packages.add(".".join(parts))
        if not parts or not all(p.isidentifier() for p in parts):
            continue
        dotted = ".".join(parts)
        rank = _SUFFIX_RANK[suffix]
        if dotted not in candidates or rank < candidates[dotted][0]:
            candidates[dotted] = (rank, path)
        for i in range(1, len(dir_parts) + 1):
            dirs.add(".".join(dir_parts[:i]))
    modules = {dotted: path for dotted, (_, path) in sorted(candidates.items())}
    namespaces = frozenset(d for d in dirs - packages if d not in modules and all(p.isidentifier() for p in d.split(".")))
    return RootIndex(modules, namespaces, frozenset(d.split(".")[0] for d in [*modules, *namespaces]))


@dataclass
class ModuleIndex:
    paths: list[str]
    projects: PyProjects
    nested: frozenset[str]  # names of the repository's Python folders and modules: never taken for external
    _roots: dict[tuple[str, str], RootIndex] = field(default_factory=dict)
    _owners: dict[str, PyProject] = field(default_factory=dict)

    def owner(self, path: str) -> PyProject:
        if path not in self._owners:
            self._owners[path] = self.projects.owner(path)
        return self._owners[path]

    def root(self, folder: str, project: PyProject) -> RootIndex:
        """Modules below `folder` that belong to `project` (files of nested projects are theirs, not its)."""
        key = (folder, project.path)
        if key not in self._roots:
            lo = 0 if not folder else bisect.bisect_left(self.paths, folder + "/")
            hi = len(self.paths) if not folder else bisect.bisect_left(self.paths, folder + "0")  # "0" follows "/"
            own = [p for p in self.paths[lo:hi] if self.owner(p) is project]
            self._roots[key] = _root_index(folder, own)
        return self._roots[key]

    def roots(self, project: PyProject) -> list[RootIndex]:
        return [self.root(r, project) for r in project.roots]

    @property
    def modules(self) -> dict[str, str]:
        """The top project's modules, its first root winning (as Python's search path)."""
        merged: dict[str, str] = {}
        for ix in self.roots(self.projects.projects[""]):
            for dotted, path in ix.modules.items():
                merged.setdefault(dotted, path)
        return merged

    def module(self, path: str, dotted: str) -> str | None:
        """The file of `dotted` in the roots of `path`'s project, if any."""
        for ix in self.roots(self.owner(path)):
            if dotted in ix.modules:
                return ix.modules[dotted]
        return None

    def defined_below(self, dotted: str) -> bool:
        """The top name is a local module of some subfolder (`backend/app/`), so it may not be external.
        Standard-library names stay external: absolute imports reach the stdlib first."""
        top = dotted.split(".")[0]
        return top in self.nested and top not in STDLIB


def build_index(paths: list[str], projects: PyProjects | None = None) -> ModuleIndex:
    paths = sorted(paths)
    if projects is None:
        projects = read_projects([p for p in paths if p.rsplit("/", 1)[-1] != "setup.py"], lambda _: b"")
    nested = set()
    for path in paths:
        split = _split(path)
        parts = split[0] if split else []
        nested.update(p for p in parts if p.isidentifier() and p != "__init__")
    return ModuleIndex(paths, projects, frozenset(nested))


def _external(dotted: str, symbol: str | None) -> Target:
    top = dotted.split(".")[0]
    return Target(f"ext:python:{top}", symbol)


def category(name: str) -> str:
    return "stdlib" if name in STDLIB else "third_party"


def _find(candidates: list[str], roots: list[RootIndex]) -> tuple[str, str] | None:
    """(dotted, file) of the first candidate found, roots in order, then candidates in order (`a.b.c`, then `a.b`)."""
    for ix in roots:
        for dotted in candidates:
            if dotted in ix.modules:
                return dotted, ix.modules[dotted]
    return None


def _absolute(path: str, candidates: list[str], index: ModuleIndex) -> tuple[str, str, str | None] | str | None:
    """Steps 1–4 of the lookup: (file, confidence, reason) when found, a reason when it is not, None to fall through.

    `candidates` are the dotted names to try, most specific first; the last one is the module the import names.
    """
    project = index.owner(path)
    own = index.roots(project)
    found = _find(candidates, own)
    if found is not None:
        return found[1], "resolved", None
    module = candidates[-1]
    if any(module in ix.namespaces for ix in own):
        return "namespace"
    for dep in project.dependencies:
        found = _find(candidates, index.roots(index.projects.projects[dep]))
        if found is not None:
            return found[1], "resolved", None
    for other in index.projects.projects.values():
        if other is not project and _find(candidates, index.roots(other)) is not None:
            return "other_project"
    top = module.split(".")[0]
    folder = path.rpartition("/")[0]
    while folder and folder != project.path and folder not in project.roots:
        ix = index.root(folder, project)
        if top in ix.tops:
            found = _find(candidates, [ix])
            return (found[1], "heuristic", "nearest_root") if found is not None else "not_found"
        folder = folder.rpartition("/")[0]
    return None


def _import_target(path: str, dotted: str, index: ModuleIndex) -> Target:
    """`import a.b.c`: the full dotted name must exist; no fallback to a parent module."""
    hit = _absolute(path, [dotted], index)
    if isinstance(hit, tuple):
        return Target(f"file:{hit[0]}", None, hit[2], hit[1])
    if hit == "namespace":
        return Target(f"unresolved:python:{dotted}", None, "namespace_package")
    if hit is not None:
        return Target(f"unresolved:python:{dotted}", None, hit)
    if _local(dotted, index):
        return Target(f"unresolved:python:{dotted}", None, "not_found")
    return _external(dotted, None)


def _local(dotted: str, index: ModuleIndex) -> bool:
    top = dotted.split(".")[0]
    return any(top in ix.tops for ix in index.roots(index.projects.projects[""])) or index.defined_below(dotted)


def _from_target(path: str, module: str, name: str, index: ModuleIndex) -> Target:
    candidates = [module] if name == "*" else [f"{module}.{name}", module]
    hit = _absolute(path, candidates, index)
    if isinstance(hit, tuple):
        return Target(f"file:{hit[0]}", name, hit[2], hit[1])
    reference = module if name == "*" else f"{module}.{name}"
    if hit == "namespace":
        return Target(f"unresolved:python:{reference}", name, "not_found")
    if hit is not None:
        return Target(f"unresolved:python:{module}", name, hit)
    if _local(module, index):
        return Target(f"unresolved:python:{module}", name, "not_found")
    return _external(module, name)


def _root_of(path: str, index: ModuleIndex) -> str:
    """The first root of the file's project that contains it."""
    project = index.owner(path)
    for root in project.roots:
        if not root or path.startswith(root + "/"):
            return root
    return project.path


def _package_parts(path: str, index: ModuleIndex) -> list[str]:
    root = _root_of(path, index)
    split = _split(path[len(root) + 1 :] if root else path)
    parts = split[0] if split else path.split("/")
    return parts[:-1]


def _relative_target(path: str, module: str, name: str, index: ModuleIndex) -> Target:
    """A relative import is looked up in the root the file itself is in, nowhere else."""
    ix = index.root(_root_of(path, index), index.owner(path))
    if name != "*" and f"{module}.{name}" in ix.modules:
        return Target(f"file:{ix.modules[f'{module}.{name}']}", name)
    if module in ix.modules:
        return Target(f"file:{ix.modules[module]}", name)
    if module in ix.namespaces:
        return Target(f"unresolved:python:{module if name == '*' else f'{module}.{name}'}", name, "not_found")
    return Target(f"unresolved:python:{module}", name, "not_found")


def resolve(path: str, record: ImportRecord, index: ModuleIndex) -> list[Target]:
    """One target per imported name of `record`, found in file `path`."""
    if record.kind == "dynamic":
        if not record.literal or record.module is None:
            return [Target(f"unresolved:python:{record.text}", None, "dynamic")]
        return [_import_target(path, record.module, index)]
    if record.kind == "import":
        return [_import_target(path, record.module, index)]

    if record.level == 0:
        return [_from_target(path, record.module, name, index) for name in record.names]

    package = _package_parts(path, index)
    drop = record.level - 1
    if drop > len(package) or len(package) - drop == 0:
        return [Target(f"unresolved:python:{record.module_text}", name, "relative_beyond_top") for name in record.names]
    base = package[: len(package) - drop]
    module = ".".join(base + ([record.module] if record.module else []))
    return [_relative_target(path, module, name, index) for name in record.names]
