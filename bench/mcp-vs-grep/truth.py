"""Ground truth for the benchmark, computed WITHOUT Graphora: Python's own `ast` module reads every import of the
package and resolves `graphora.*` module names to files. `--check graph.json` then compares the result with the
graph Graphora built, edge by edge, and fails on any difference.

usage: python truth.py <repo root with graphora/> [--check graph.json] [--write questions.json]
"""

from __future__ import annotations

import ast
import json
import sys
from collections import defaultdict
from pathlib import Path


_FILES: dict[Path, frozenset[str]] = {}


def module_file(root: Path, dotted: str) -> str | None:
    """Exact-case lookup: on a case-insensitive disk `store/Store.py` must not match `store/store.py`."""
    if root not in _FILES:
        _FILES[root] = frozenset(p.relative_to(root).as_posix() for p in root.rglob("*.py"))
    base = "/".join(dotted.split("."))
    for candidate in (f"{base}.py", f"{base}/__init__.py"):
        if candidate in _FILES[root]:
            return candidate
    return None


def imports(root: Path) -> dict[str, set[str]]:
    """file -> files it imports (inside the package only)."""
    out: dict[str, set[str]] = {}
    for path in sorted(root.rglob("*.py")):
        rel = path.relative_to(root).as_posix()
        package = rel.split("/")[:-1]
        found: set[str] = set()
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                up = package[: len(package) - (node.level - 1)] if node.level else []
                base = ".".join(up + ([node.module] if node.module else []))
                # `from a import b`: b may be a submodule; otherwise the name lives in a itself
                names = [f"{base}.{a.name}" if module_file(root, f"{base}.{a.name}") else base for a in node.names]
            for name in names:
                target = module_file(root, name) if name.startswith("graphora") else None
                if target and target != rel:
                    found.add(target)
        out[rel] = found
    return out


def reverse(deps: dict[str, set[str]]) -> dict[str, set[str]]:
    rev: dict[str, set[str]] = defaultdict(set)
    for source, targets in deps.items():
        for t in targets:
            rev[t].add(source)
    return rev


def closure(start: str, edges: dict[str, set[str]]) -> set[str]:
    seen: set[str] = set()
    todo = [start]
    while todo:
        for nxt in edges.get(todo.pop(), ()):
            if nxt not in seen and nxt != start:
                seen.add(nxt)
                todo.append(nxt)
    return seen


def in_cycles(deps: dict[str, set[str]]) -> set[str]:
    return {f for f in deps if f in closure_with_self(f, deps)}


def closure_with_self(start: str, edges: dict[str, set[str]]) -> set[str]:
    seen: set[str] = set()
    todo = list(edges.get(start, ()))
    while todo:
        n = todo.pop()
        if n not in seen:
            seen.add(n)
            todo.extend(edges.get(n, ()))
    return seen


def definitions(root: Path, name: str) -> list[str]:
    out = []
    for path in sorted(root.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        if any(isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name for n in tree.body):
            out.append(path.relative_to(root).as_posix())
    return out


def check(deps: dict[str, set[str]], graph: Path) -> list[str]:
    doc = json.loads(graph.read_text())
    theirs: dict[str, set[str]] = defaultdict(set)
    for e in doc["edges"]:
        if e["source"].startswith("file:") and e["target"].startswith("file:") and e["confidence"] != "unresolved":
            if e["source"] != e["target"]:
                theirs[e["source"][5:]].add(e["target"][5:])
    diffs = []
    for f in sorted(set(deps) | set(theirs)):
        mine, other = deps.get(f, set()), theirs.get(f, set())
        if mine != other:
            diffs.append(f"{f}: only ast {sorted(mine - other)}, only graphora {sorted(other - mine)}")
    return diffs


def main() -> int:
    root = Path(sys.argv[1])
    deps = imports(root)
    rev = reverse(deps)
    if "--check" in sys.argv:
        diffs = check(deps, Path(sys.argv[sys.argv.index("--check") + 1]))
        print(f"files: {len(deps)}, links: {sum(len(v) for v in deps.values())}, differences with Graphora: {len(diffs)}")
        print("\n".join(diffs))
        if diffs:
            return 1
    if "--write" in sys.argv:
        path = Path(sys.argv[sys.argv.index("--write") + 1])
        questions = json.loads(path.read_text())
        for q in questions["questions"]:
            kind, arg = q["kind"], q.get("target")
            if kind == "dependents":
                q["expected"] = sorted(rev[arg])
            elif kind == "dependencies":
                q["expected"] = sorted(deps[arg])
            elif kind == "impact":
                q["expected"] = sorted(closure(arg, rev))
            elif kind == "cycles":
                q["expected"] = sorted(in_cycles(deps))
            elif kind == "definition":
                q["expected"] = definitions(root, q["name"])
            elif kind == "reaches":
                q["expected"] = "yes" if q["other"] in closure(arg, deps) else "no"
        path.write_text(json.dumps(questions, indent=2) + "\n")
        print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
