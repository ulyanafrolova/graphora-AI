"""Python projects of a repository, read as data (specs/020-python-source-roots research R1–R6).

A folder with `pyproject.toml`, `setup.cfg` or `setup.py` is a project, and so is the top of the analyzed folder.
`setup.py` is code: only its presence counts, it is never read or run.
"""

from __future__ import annotations

import configparser
import fnmatch
import posixpath
import re
import tomllib
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any

MARKERS = ("pyproject.toml", "setup.cfg", "setup.py")
_FILE_URL = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[[^\]]*\])?\s*@\s*file:(?!//)(\S+?)\s*(?:;.*)?$")
_NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")


@dataclass(frozen=True)
class PyProject:
    path: str  # "" for the top
    roots: tuple[str, ...]
    name: str | None = None
    dependencies: tuple[str, ...] = ()  # paths of projects declared as local dependencies


@dataclass(frozen=True)
class PyProjects:
    projects: dict[str, PyProject]
    invalid: tuple[str, ...] = ()
    _by_depth: tuple[str, ...] = field(default=(), compare=False, repr=False)

    def owner(self, path: str) -> PyProject:
        """The nearest project that contains the file."""
        for folder in self._by_depth:
            if folder == "" or path.startswith(folder + "/"):
                return self.projects[folder]
        return self.projects[""]


def normalize(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _join(base: str, rel: str) -> str | None:
    """`rel` below `base`, or None when it leaves the analyzed folder or is absolute."""
    if rel.startswith("/") or "\\" in rel:
        return None
    joined = posixpath.normpath(posixpath.join(base, rel)) if base else posixpath.normpath(rel)
    if joined == ".":
        return ""
    if joined == ".." or joined.startswith("../"):
        return None
    return joined


def _inside(folder: str, project: str) -> bool:
    return project == "" or folder == project or folder.startswith(project + "/")


def _table(data: Any, *keys: str) -> Any:
    for key in keys:
        data = data.get(key) if isinstance(data, dict) else None
    return data


def _strings(value: Any) -> list[str]:
    return [v for v in value if isinstance(v, str)] if isinstance(value, list) else []


def _toml_roots(data: dict) -> list[str]:
    roots: list[str] = []
    package_dir = _table(data, "tool", "setuptools", "package-dir")
    if isinstance(package_dir, dict) and isinstance(package_dir.get(""), str):
        roots.append(package_dir[""])
    roots += _strings(_table(data, "tool", "setuptools", "packages", "find", "where"))
    roots += [posixpath.dirname(p.rstrip("/")) for p in _strings(_table(data, "tool", "hatch", "build", "targets", "wheel", "packages"))]
    for entry in _table(data, "tool", "poetry", "packages") or []:
        if isinstance(entry, dict) and isinstance(entry.get("from"), str):
            roots.append(entry["from"])
    return roots


def _cfg_roots(parser: configparser.ConfigParser) -> list[str]:
    roots: list[str] = []
    for line in parser.get("options", "package_dir", fallback="").splitlines():
        key, eq, value = line.partition("=")
        if eq and not key.strip() and value.strip():
            roots.append(value.strip())
    roots += [w.strip() for w in parser.get("options.packages.find", "where", fallback="").split() if w.strip()]
    return roots


@dataclass
class _Raw:
    roots: list[str] = field(default_factory=list)
    name: str | None = None
    deps: list[tuple[str, str]] = field(default_factory=list)  # ("path", relative) or ("workspace", name), in order
    members: list[str] = field(default_factory=list)
    exclude: list[str] = field(default_factory=list)
    is_workspace: bool = False


def _requirements(data: dict) -> list[str]:
    reqs = _strings(_table(data, "project", "dependencies"))
    for group in (_table(data, "project", "optional-dependencies") or {}).values():
        reqs += _strings(group)
    for group in (_table(data, "dependency-groups") or {}).values():
        reqs += _strings(group)
    return reqs


def _from_toml(data: dict, raw: _Raw) -> None:
    raw.roots += _toml_roots(data)
    name = _table(data, "project", "name")
    raw.name = normalize(name) if isinstance(name, str) else None
    sources = _table(data, "tool", "uv", "sources") or {}
    sources = {normalize(k): v for k, v in sources.items()} if isinstance(sources, dict) else {}
    for req in _requirements(data):
        url = _FILE_URL.match(req)
        if url:
            raw.deps.append(("path", url.group(2)))
            continue
        named = _NAME.match(req)
        source = sources.get(normalize(named.group(1))) if named else None
        if isinstance(source, dict) and isinstance(source.get("path"), str):
            raw.deps.append(("path", source["path"]))
        elif isinstance(source, dict) and source.get("workspace") is True and named:
            raw.deps.append(("workspace", normalize(named.group(1))))
    poetry = [_table(data, "tool", "poetry", "dependencies")]
    poetry += [_table(g, "dependencies") for g in (_table(data, "tool", "poetry", "group") or {}).values()]
    for deps in poetry:
        for spec in (deps or {}).values():
            if isinstance(spec, dict) and isinstance(spec.get("path"), str):
                raw.deps.append(("path", spec["path"]))
    workspace = _table(data, "tool", "uv", "workspace")
    if isinstance(workspace, dict):
        raw.is_workspace = True
        raw.members = _strings(workspace.get("members"))
        raw.exclude = _strings(workspace.get("exclude"))


def read_projects(files: Iterable[str], read: Callable[[str], bytes]) -> PyProjects:
    paths = sorted(files)
    folders = {""}
    for p in paths:
        parts = p.split("/")[:-1]
        folders.update("/".join(parts[: i + 1]) for i in range(len(parts)))
    raws: dict[str, _Raw] = {"": _Raw()}
    invalid: list[str] = []
    for p in paths:
        folder, _, base = p.rpartition("/")
        if base not in MARKERS:
            continue
        raw = raws.setdefault(folder, _Raw())
        if base == "setup.py":
            continue
        text = read(p).decode("utf-8", errors="replace")
        try:
            if base == "pyproject.toml":
                _from_toml(tomllib.loads(text), raw)
            else:
                parser = configparser.ConfigParser(interpolation=None)
                parser.read_string(text)
                raw.roots += _cfg_roots(parser)
        except (tomllib.TOMLDecodeError, configparser.Error):
            invalid.append(p)

    def roots_of(path: str, raw: _Raw) -> tuple[str, ...]:
        found: list[str] = []
        for rel in [*raw.roots, "src"]:
            root = _join(path, rel)
            if root is not None and root in folders and _inside(root, path) and root not in found:
                found.append(root)
        return (*[r for r in found if r != path], path)

    def workspace_root(path: str) -> str | None:
        for folder in sorted(raws, key=len, reverse=True):
            if raws[folder].is_workspace and _inside(path, folder):
                return folder
        return None

    def members(root: str) -> list[str]:
        raw = raws[root]
        def match(project: str, globs: list[str]) -> bool:
            rel = project[len(root) + 1 :] if root else project
            return any(fnmatch.fnmatchcase(rel, _join("", g) or "") for g in globs)
        return [p for p in sorted(raws) if p != root and _inside(p, root) and match(p, raw.members) and not match(p, raw.exclude)]

    projects: dict[str, PyProject] = {}
    for path in sorted(raws):
        raw = raws[path]
        deps: list[str] = []
        ws = workspace_root(path)
        for kind, value in raw.deps:
            if kind == "path":
                target = _join(path, value)
            else:
                named = [m for m in members(ws) if raws[m].name == value] if ws is not None else []
                target = named[0] if named else None
            if target is not None and target in raws and target != path and target not in deps:
                deps.append(target)
        projects[path] = PyProject(path, roots_of(path, raw), raw.name, tuple(deps))
    by_depth = tuple(sorted(projects, key=lambda p: (-p.count("/") - (p != ""), p)))
    return PyProjects(projects, tuple(sorted(invalid)), by_depth)
