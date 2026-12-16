"""The one graph query layer: an index over a graph document and the questions asked of it (constitution VII,
specs/004-graph-queries research § R3–R10). API, MCP, agents and the verifier call these functions."""

from __future__ import annotations

import dataclasses
from collections import Counter, defaultdict
from collections.abc import Sequence
from itertools import combinations
from typing import TypeVar

import networkx as nx

from graphora.graph.model import (
    AssetNode,
    CoverageFile,
    Edge,
    ExternalNode,
    FileNode,
    GraphDocument,
    Node,
    ProjectNode,
    SolutionNode,
    UnresolvedNode,
)
from graphora.graph.project_view import ProjectLink, ProjectView
from graphora.graph.results import (
    Answer,
    Completeness,
    Component,
    ComponentLink,
    CycleCut,
    CycleGroup,
    DefinitionMatch,
    Item,
    Link,
    Overview,
    ProjectSummary,
    Question,
    strongest,
    weakest,
)
from graphora.graph.serialize import SCHEMA_VERSION, edge_sort_key

T = TypeVar("T")
MAX_CHANGED = 500  # changed paths of one change_impact question (specs/024-change-impact)


class NodeNotFound(Exception):
    """`status`: detected_only, not_code, a skip reason, ambiguous, invalid_path or not_in_snapshot."""

    def __init__(self, target: str, status: str, message: str) -> None:
        super().__init__(message)
        self.target = target
        self.status = status
        self.message = message


class GraphIndex:
    """Built once per document by `index()`; read-only afterwards, so queries can share it."""

    def __init__(self, doc: GraphDocument) -> None:
        self.doc = doc
        self.nodes: dict[str, Node] = {n.id: n for n in sorted(doc.nodes, key=lambda n: n.id)}
        self.coverage: dict[str, CoverageFile] = {f.path: f for f in doc.files}

        pairs: dict[tuple[str, str], list[Edge]] = defaultdict(list)
        unresolved: dict[str, list[Edge]] = defaultdict(list)
        for e in doc.edges:
            if e.confidence == "unresolved":
                unresolved[e.source].append(e)
            else:
                pairs[(e.source, e.target)].append(e)
        self.unresolved: dict[str, tuple[Edge, ...]] = {
            source: tuple(sorted(edges, key=edge_sort_key)) for source, edges in sorted(unresolved.items())
        }
        self.links = _digraph(
            [i for i, n in self.nodes.items() if not isinstance(n, UnresolvedNode)],
            {pair: tuple(sorted(edges, key=edge_sort_key)) for pair, edges in pairs.items()},
        )
        self._runtime_links: nx.DiGraph | None = None
        self._barrels: dict[bool, dict[tuple[str, str], Link]] = {}
        self._project_view: ProjectView | None = None

        # `ambiguous_project` (007) is a fact about ownership, not an error in the file
        flagged = sum(1 for f in doc.files if f.status == "analyzed" and {"parse_error", "unreadable"} & set(f.flags))
        self.completeness = Completeness(
            unresolved_imports=sum(len(edges) for edges in self.unresolved.values()),
            not_analyzed_files=sum(1 for f in doc.files if f.status == "detected_only"),
            files_with_errors=flagged,
        )

    def link(self, source: str, target: str, include_type_only: bool = True) -> Link:
        return _make_link(source, target, _links(self, include_type_only).edges[source, target]["edges"])


def _digraph(nodes: list[str], pairs: dict[tuple[str, str], tuple[Edge, ...]]) -> nx.DiGraph:
    """Nodes and links are inserted in sorted id order, so NetworkX iteration order is fixed (FR-015)."""
    g = nx.DiGraph()
    g.add_nodes_from(sorted(nodes))
    for pair in sorted(pairs):
        g.add_edge(*pair, edges=pairs[pair])
    return g


def index(doc: GraphDocument) -> GraphIndex:
    return GraphIndex(doc)


def _links(ix: GraphIndex, include_type_only: bool) -> nx.DiGraph:
    """The link graph; without type-only edges a link keeps its other edges or disappears (research § R3)."""
    if include_type_only:
        return ix.links
    if ix._runtime_links is None:
        pairs = {}
        for source, target, data in ix.links.edges(data=True):
            kept = tuple(e for e in data["edges"] if not e.type_only)
            if kept:
                pairs[(source, target)] = kept
        ix._runtime_links = _digraph(list(ix.links.nodes), pairs)
    return ix._runtime_links


def _check_limit(limit: int | None) -> None:
    if limit is not None and limit < 0:
        raise ValueError(f"limit must be 0 or more, got {limit}")


def _limit(items: list[T], limit: int | None) -> tuple[list[T], int, bool]:
    _check_limit(limit)
    total = len(items)
    if limit is None:
        return items, total, False
    return items[:limit], total, total > limit


def _skip_reason(ix: GraphIndex, path: str) -> str | None:
    for s in ix.doc.skipped:
        if path == s.path or path.startswith(s.path + "/"):
            return s.reason
    return None


def resolve(ix: GraphIndex, target: str) -> str:
    """A node id from an id, a repository-relative path or an external package name (research § R10)."""
    if target in ix.nodes:
        return target

    if "\\" in target or target.startswith("/") or ".." in target.split("/"):
        raise NodeNotFound(target, "invalid_path", f"{target} is not a repository-relative path (no '\\', '/' at the start or '..')")
    path = target
    while path.startswith("./"):
        path = path[2:]
    path = path.rstrip("/")
    for node_id in (f"file:{path}", f"asset:{path}", f"project:{path}", f"solution:{path}"):
        if node_id in ix.nodes:
            return node_id

    candidates = (f"ext:npm:{target}", f"ext:python:{target}", f"ext:nuget:{target}", f"ext:dotnet:{target}")
    externals = [i for i in candidates if i in ix.nodes]
    if len(externals) == 1:
        return externals[0]
    if externals:
        raise NodeNotFound(target, "ambiguous", f"{target} is ambiguous: use {' or '.join(externals)}")

    covered = ix.coverage.get(path)
    if covered is not None and covered.status != "analyzed":
        raise NodeNotFound(target, covered.status, f"{target} is {covered.status} (not analyzed)")
    reason = _skip_reason(ix, path)
    if reason is not None:
        raise NodeNotFound(target, reason, f"{target} is skipped ({reason})")
    raise NodeNotFound(target, "not_in_snapshot", f"{target} is not in snapshot {ix.doc.snapshot}")


# --- questions ----------------------------------------------------------------------------------------------


def _kind(node_id: str) -> str:
    return {"file": "file", "ext": "external", "asset": "asset", "project": "project", "solution": "solution"}[node_id.split(":", 1)[0]]


def _make_link(source: str, target: str, edges: tuple[Edge, ...]) -> Link:
    return Link(source, target, edges, strongest(e.confidence for e in edges), all(e.type_only for e in edges))


def _item(node: str, chain: tuple[Link, ...], distance: int | None = None) -> Item:
    return Item(
        node=node,
        kind=_kind(node),
        chain=chain,
        confidence=weakest(link.confidence for link in chain),
        type_only=any(link.type_only for link in chain),
        distance=distance,
    )


def _check_depth(max_depth: int | None) -> None:
    if max_depth is not None and max_depth < 1:
        raise ValueError(f"max_depth must be 1 or more, got {max_depth}")


def _answer(ix: GraphIndex, question: Question, target: str | None, options: dict, items: list[Item], limit: int | None, **extra) -> Answer:
    shown, total, truncated = _limit(items, limit)
    return Answer(
        snapshot=ix.doc.snapshot,
        question=question,
        target=target,
        options=options,
        total=total,
        truncated=truncated,
        items=tuple(shown),
        completeness=ix.completeness,
        **extra,
    )


def dependencies(
    ix: GraphIndex, target: str, *, include_type_only: bool = True, limit: int | None = None, level: str = "file"
) -> Answer:
    """What the node imports or re-exports, one item per target in id order (FR-004)."""
    _check_limit(limit)
    if _project_level(level, include_type_only=include_type_only):
        return _project_neighbours(ix, target, "dependencies", limit)
    node = resolve(ix, target)
    g = _links(ix, include_type_only)
    items = [_item(dep, (ix.link(node, dep, include_type_only),)) for dep in sorted(g.successors(node))]
    unresolved = tuple(e for e in ix.unresolved.get(node, ()) if include_type_only or not e.type_only)
    options = {"include_type_only": include_type_only, "limit": limit}
    return _answer(ix, "dependencies", node, options, items, limit, unresolved=unresolved)


def matches_symbol(e: Edge, symbol: str) -> bool:
    """The `symbol` rule of dependents, shared with the claim verifier (specs/011-claim-verifier research § R5)."""
    if e.type == "type_reference" and e.symbol is not None and e.symbol.endswith("." + symbol):
        return True  # 008: C# types are stored by full name; `--symbol Mailer` finds `App.Services.Mailer`
    return e.symbol == symbol or (e.type == "reexports" and e.alias == symbol)


def dependents(
    ix: GraphIndex,
    target: str,
    *,
    symbol: str | None = None,
    include_type_only: bool = True,
    follow_barrels: bool = False,
    limit: int | None = None,
    level: str = "file",
) -> Answer:
    """The files that import or re-export the node, one item per file in id order (FR-005). With
    `follow_barrels`, also the files that import a name the node defines through re-exporting files (FR-010)."""
    _check_limit(limit)
    if _project_level(level, include_type_only=include_type_only, symbol=symbol, follow_barrels=follow_barrels):
        return _project_neighbours(ix, target, "dependents", limit)
    node = resolve(ix, target)
    g = _links(ix, include_type_only)
    found = {}
    for dep in g.predecessors(node):
        edges = g.edges[dep, node]["edges"]
        if symbol is not None:
            edges = tuple(e for e in edges if matches_symbol(e, symbol))
            if not edges:
                continue
        found[dep] = _make_link(dep, node, edges)
    if follow_barrels:
        for (dep, defining), link in _barrel_links(ix, include_type_only, symbol).items():
            if defining == node and dep not in found:
                found[dep] = link
    items = [_item(dep, (found[dep],)) for dep in sorted(found)]
    options = {"follow_barrels": follow_barrels, "include_type_only": include_type_only, "limit": limit, "symbol": symbol}
    return _answer(ix, "dependents", node, options, items, limit)


def impact(
    ix: GraphIndex,
    target: str,
    *,
    max_depth: int | None = None,
    include_type_only: bool = True,
    follow_barrels: bool = False,
    limit: int | None = None,
    level: str = "file",
) -> Answer:
    """Every file that depends on the node transitively, nearest first, each with one chain to it (FR-006,
    research § R5). Links are walked backwards from the target; only files have dependents, so `ext:` and
    `asset:` nodes are never passed through."""
    _check_limit(limit)
    _check_depth(max_depth)
    if _project_level(level, include_type_only=include_type_only, follow_barrels=follow_barrels):
        return _project_impact(ix, target, max_depth, limit)
    node = resolve(ix, target)
    g = _links(ix, include_type_only)
    barrels = _barrel_links(ix, include_type_only) if follow_barrels else {}
    barrel_preds: dict[str, set[str]] = defaultdict(set)
    barrel_succs: dict[str, set[str]] = defaultdict(set)
    for dep, defining in barrels:
        barrel_preds[defining].add(dep)
        barrel_succs[dep].add(defining)

    def preds(n: str) -> set[str]:
        return set(g.predecessors(n)) | barrel_preds[n] if n in g else barrel_preds[n]

    distance = {node: 0}
    level = [node]
    depth = 0
    while level and (max_depth is None or depth < max_depth):
        depth += 1
        level = sorted({dep for n in level for dep in preds(n) if dep not in distance})
        for dep in level:
            distance[dep] = depth
    cut = max_depth is not None and any(dep not in distance for n in level for dep in preds(n))

    def next_hop(n: str) -> str:
        succs = set(g.successors(n)) | barrel_succs[n]
        return min(s for s in succs if distance.get(s) == distance[n] - 1)

    def link(a: str, b: str) -> Link:
        return ix.link(a, b, include_type_only) if g.has_edge(a, b) else barrels[(a, b)]

    items = []
    for dep in sorted((n for n in distance if n != node), key=lambda n: (distance[n], n)):
        chain = []
        current = dep
        while current != node:
            hop = next_hop(current)
            chain.append(link(current, hop))
            current = hop
        items.append(_item(dep, tuple(chain), distance[dep]))
    options = {"follow_barrels": follow_barrels, "include_type_only": include_type_only, "limit": limit, "max_depth": max_depth}
    return _answer(ix, "impact", node, options, items, limit, cut=cut)


def change_impact(
    ix: GraphIndex,
    targets: Sequence[str],
    *,
    max_depth: int | None = None,
    include_type_only: bool = True,
    limit: int | None = None,
) -> Answer:
    """What a set of changed files can break (specs/024-change-impact): every file that depends on any of them,
    nearest first, each with one chain of imports to the nearest changed file. A path without a node (a deleted or
    skipped file, documentation) is listed in `not_in_graph` with the reason and does not fail the answer. `tests`
    are the test files among the changed and the affected files, all of them, whatever the limit."""
    _check_limit(limit)
    _check_depth(max_depth)
    given = sorted({t for t in targets if t})
    if not given:
        raise ValueError("change_impact needs at least one changed path")
    if len(given) > MAX_CHANGED:
        raise ValueError(f"change_impact takes at most {MAX_CHANGED} changed paths, got {len(given)}")
    changed: set[str] = set()
    missing: list[tuple[str, str]] = []
    for target in given:
        try:
            changed.add(resolve(ix, target))
        except NodeNotFound as exc:
            missing.append((target, exc.status))
    g = _links(ix, include_type_only)

    distance = dict.fromkeys(sorted(changed), 0)
    level = sorted(changed)
    depth = 0
    while level and (max_depth is None or depth < max_depth):
        depth += 1
        level = sorted({dep for n in level if n in g for dep in g.predecessors(n) if dep not in distance})
        for dep in level:
            distance[dep] = depth
    cut = max_depth is not None and any(dep not in distance for n in level if n in g for dep in g.predecessors(n))

    items = []
    for dep in sorted((n for n in distance if n not in changed), key=lambda n: (distance[n], n)):
        chain = []
        current = dep
        while current not in changed:
            hop = min(s for s in g.successors(current) if distance.get(s) == distance[current] - 1)
            chain.append(ix.link(current, hop, include_type_only))
            current = hop
        items.append(_item(dep, tuple(chain), distance[dep]))
    tests = tuple(sorted(n for n in distance if n.startswith("file:") and _is_test(n.partition(":")[2])))
    options = {"include_type_only": include_type_only, "limit": limit, "max_depth": max_depth, "targets": given}
    return _answer(
        ix, "change_impact", None, options, items, limit, cut=cut, changed=tuple(sorted(changed)), not_in_graph=tuple(missing), tests=tests
    )


def _defines(node: FileNode, name: str) -> bool:
    return any(name in (d.exported_as or ()) for d in node.definitions) or any(x.name == name for x in node.exports or ())


def _py_defines(node: FileNode, name: str) -> bool:
    return any(d.name == name and d.kind in ("class", "function") for d in node.definitions)


def _py_binds(imports: dict[str, list[Edge]], node: FileNode, name: str) -> bool:
    return _py_defines(node, name) or any((e.alias or e.symbol) == name for e in imports.get(node.id, ()))


def _trace_py(
    ix: GraphIndex, imports: dict[str, list[Edge]], file_id: str, name: str, seen: frozenset[str]
) -> tuple[str, tuple[Edge, ...]] | None:
    """Where `name`, importable from Python file `file_id`, comes from, and the import edges that lead there
    (specs/017-python-barrels research § R3). A definition stops the walk; an import binding the name is followed,
    and a target that neither defines nor imports it is where the name comes from."""
    node = ix.nodes.get(file_id)
    if not isinstance(node, FileNode) or node.language != "python":
        return None
    if _py_defines(node, name):
        return file_id, ()
    seen = seen | {file_id}
    for e in imports.get(file_id, ()):
        if (e.alias or e.symbol) != name or e.target in seen:
            continue
        target = ix.nodes.get(e.target)
        if e.symbol is None or not isinstance(target, FileNode) or not _py_binds(imports, target, e.symbol):
            return e.target, (e,)
        found = _trace_py(ix, imports, e.target, e.symbol, seen)
        if found is not None:
            return found[0], (e,) + found[1]
    return None


def _trace(
    ix: GraphIndex, reexports: dict[str, list[Edge]], file_id: str, name: str, seen: frozenset[str]
) -> tuple[str, tuple[Edge, ...]] | None:
    """Where `name`, as exported by TS/JS file `file_id`, is defined, and the re-export edges that lead there
    (research § R8). A file already on the path stops it; Python files go through `_trace_py`."""
    node = ix.nodes.get(file_id)
    if not isinstance(node, FileNode) or node.exports is None:
        return None
    if _defines(node, name):
        return file_id, ()
    seen = seen | {file_id}
    for r in reexports.get(file_id, ()):
        if r.target in seen:
            continue
        if r.symbol == "*" and r.alias == name:  # export * as name from "./x": the whole module
            return r.target, (r,)
        if r.symbol != "*" and (r.alias or r.symbol) == name:
            found = _trace(ix, reexports, r.target, r.symbol, seen)
            if found is not None:
                return found[0], (r,) + found[1]
    for r in reexports.get(file_id, ()):
        if r.symbol == "*" and r.alias is None and r.target not in seen:
            found = _trace(ix, reexports, r.target, name, seen)
            if found is not None:
                return found[0], (r,) + found[1]
    return None


def _barrel_links(ix: GraphIndex, include_type_only: bool, symbol: str | None = None) -> dict[tuple[str, str], Link]:
    """Derived links (importer, defining file) for names imported from re-exporting files. `edges` are the
    import edges, `via` the re-export edges of the first of them; a pair already linked directly is left out."""
    if symbol is None and include_type_only in ix._barrels:
        return ix._barrels[include_type_only]
    kept = [e for e in sorted(ix.doc.edges, key=edge_sort_key) if e.confidence != "unresolved" and (include_type_only or not e.type_only)]
    reexports: dict[str, list[Edge]] = defaultdict(list)
    py_imports: dict[str, list[Edge]] = defaultdict(list)
    for e in kept:
        if e.type == "reexports" and e.target.startswith("file:"):
            reexports[e.source].append(e)
        elif e.type == "imports" and e.form == "static" and e.symbol != "*" and e.target.startswith("file:") and e.extractor.startswith("python-adapter@"):
            py_imports[e.source].append(e)

    found: dict[tuple[str, str], tuple[list[Edge], tuple[Edge, ...]]] = {}
    for e in kept:
        if e.type != "imports" or e.symbol in (None, "*") or (symbol is not None and e.symbol != symbol):
            continue
        target = ix.nodes.get(e.target)
        if isinstance(target, FileNode) and target.language == "python":
            traced = _trace_py(ix, py_imports, e.target, e.symbol, frozenset())
        else:
            traced = _trace(ix, reexports, e.target, e.symbol, frozenset())
        if traced is None or traced[0] in (e.target, e.source):
            continue
        pair = (e.source, traced[0])
        if pair not in found:
            found[pair] = ([], traced[1])
        found[pair][0].append(e)

    direct = _links(ix, include_type_only)
    out = {}
    for pair in sorted(found):
        if direct.has_edge(*pair):
            continue
        edges, via = tuple(found[pair][0]), found[pair][1]
        out[pair] = Link(
            source=pair[0],
            target=pair[1],
            edges=edges,
            confidence=weakest([strongest(e.confidence for e in edges)] + [v.confidence for v in via]),
            type_only=all(e.type_only for e in edges) or any(v.type_only for v in via),
            via=via,
        )
    if symbol is None:
        ix._barrels[include_type_only] = out
    return out


def _loops(g: nx.DiGraph) -> list[tuple[str, ...]]:
    """Groups of files in a loop: components of two or more files, and single files that import themselves."""
    groups = []
    for component in nx.strongly_connected_components(g):
        files = tuple(sorted(component))
        if len(files) > 1 or g.has_edge(files[0], files[0]):
            groups.append(files)
    return sorted(groups)


def _shortest_cycle(g: nx.DiGraph, start: str, members: set[str]) -> list[str]:
    """Nodes of the shortest cycle through `start`, inside the group, by breadth-first search with neighbours in
    id order; the first node found that links back to `start` closes it (research § R6)."""
    if g.has_edge(start, start):
        return [start]
    parent = {start: start}
    queue = [start]
    for current in queue:
        for nxt in sorted(g.successors(current)):
            if nxt not in members or nxt in parent:
                continue
            parent[nxt] = current
            if g.has_edge(nxt, start):
                path = [nxt]
                while path[-1] != start:
                    path.append(parent[path[-1]])
                return path[::-1]
            queue.append(nxt)
    raise AssertionError(f"{start} is in a loop but no cycle was found")


CUT_BUDGET = 200_000  # acyclicity checks of the exact search before it falls back to greedy
CUT_EXACT_FILES = 20


def _greedy_cut(g: nx.DiGraph) -> list[tuple[str, str]]:
    g = g.copy()
    chosen = []
    while not nx.is_directed_acyclic_graph(g):
        on: Counter[tuple[str, str]] = Counter()
        for n, cycle in enumerate(nx.simple_cycles(g)):
            if n >= 10_000:
                break
            on.update(zip(cycle, cycle[1:] + cycle[:1], strict=True))
        if not on:
            on.update({(a, b): g.in_degree(a) * g.out_degree(b) for a, b in g.edges})
        pick = min(on, key=lambda pair: (-on[pair], len(g.edges[pair]["edges"]), pair))
        g.remove_edge(*pick)
        chosen.append(pick)
    return chosen


def _exact_cut(g: nx.DiGraph) -> list[tuple[str, str]] | None:
    """The fewest links that leave `g` acyclic, then fewest import edges, then path order; None over budget."""
    links = sorted(g.edges, key=lambda pair: (len(g.edges[pair]["edges"]), pair))
    checks = 0
    for k in range(1, len(links) + 1):
        best = None
        for combo in combinations(links, k):
            checks += 1
            if checks > CUT_BUDGET:
                return None
            h = g.copy()
            h.remove_edges_from(combo)
            if nx.is_directed_acyclic_graph(h):
                cost = (sum(len(g.edges[pair]["edges"]) for pair in combo), sorted(combo))
                best = cost if best is None or cost < best else best
        if best is not None:
            return best[1]
    return None


def _suggested_cut(ix: GraphIndex, g: nx.DiGraph, include_type_only: bool) -> CycleCut:
    exact = _exact_cut(g) if g.number_of_nodes() <= CUT_EXACT_FILES else None
    pairs = exact if exact is not None else _greedy_cut(g)
    links = tuple(ix.link(a, b, include_type_only) for a, b in sorted(pairs))
    return CycleCut("exact" if exact is not None else "greedy", links)


def cycles(ix: GraphIndex, *, include_type_only: bool = True, limit: int | None = None, level: str = "file") -> Answer:
    """Every group of files that depend on each other in a loop, with one example cycle each (FR-008)."""
    _check_limit(limit)
    if _project_level(level, include_type_only=include_type_only):
        return _project_cycles(ix, limit)
    links = _links(ix, include_type_only)
    files = links.subgraph(n for n in links.nodes if n.startswith("file:"))
    runtime = _links(ix, include_type_only=False)
    groups = []
    for members in _loops(files):
        path = _shortest_cycle(files, members[0], set(members))
        cycle = tuple(ix.link(a, b, include_type_only) for a, b in zip(path, path[1:] + path[:1], strict=True))
        groups.append(
            CycleGroup(
                files=members,
                cycle=cycle,
                type_only=not _loops(runtime.subgraph(members)),
                confidence=weakest(link.confidence for link in cycle),
                suggested_cut=_suggested_cut(ix, files.subgraph(members), include_type_only),
            )
        )
    shown, total, truncated = _limit(groups, limit)
    return Answer(
        snapshot=ix.doc.snapshot,
        question="cycles",
        target=None,
        options={"include_type_only": include_type_only, "limit": limit},
        total=total,
        truncated=truncated,
        groups=tuple(shown),
    )


def neighbors(ix: GraphIndex, target: str, *, include_type_only: bool = True, limit: int | None = None) -> Answer:
    """What the node imports and what imports it, together (FR-007). The limit cuts each list on its own."""
    _check_limit(limit)
    out = dependencies(ix, target, include_type_only=include_type_only)
    into = dependents(ix, target, include_type_only=include_type_only)
    outgoing, out_total, out_cut = _limit(list(out.items or ()), limit)
    incoming, in_total, in_cut = _limit(list(into.items or ()), limit)
    return Answer(
        snapshot=ix.doc.snapshot,
        question="neighbors",
        target=out.target,
        options={"include_type_only": include_type_only, "limit": limit},
        total=out_total + in_total,
        truncated=out_cut or in_cut,
        outgoing=tuple(outgoing),
        incoming=tuple(incoming),
        unresolved=out.unresolved,
        completeness=ix.completeness,
    )


def key_files(ix: GraphIndex, *, include_type_only: bool = True, limit: int | None = 10) -> Answer:
    """Project files ranked by transitive dependents, then direct dependents, then path (FR-009, research § R7).

    Each file's dependents are counted once on the condensation (every loop squeezed into one node), walked in
    topological order; sets of files are Python ints used as bitsets, one bit per file in id order. Files in one
    loop share the set and never count themselves."""
    _check_limit(limit)
    links = _links(ix, include_type_only)
    files = links.subgraph(n for n in links.nodes if n.startswith("file:"))
    bit = {f: 1 << i for i, f in enumerate(sorted(files.nodes))}
    dag = nx.condensation(files)
    members = {c: sum(bit[f] for f in dag.nodes[c]["members"]) for c in dag.nodes}
    reach: dict[int, int] = {}
    for c in nx.topological_sort(dag):
        reach[c] = 0
        for p in dag.predecessors(c):
            reach[c] |= reach[p] | members[p]

    items = []
    for f in files.nodes:
        component = dag.graph["mapping"][f]
        transitive = ((reach[component] | members[component]) & ~bit[f]).bit_count()
        if transitive == 0:
            continue
        direct = sum(1 for p in files.predecessors(f) if p != f)
        items.append(Item(node=f, kind="file", transitive_dependents=transitive, direct_dependents=direct))
    items.sort(key=lambda i: (-(i.transitive_dependents or 0), -(i.direct_dependents or 0), i.node))
    return _answer(ix, "key_files", None, {"include_type_only": include_type_only, "limit": limit}, items, limit)


def hotspots(ix: GraphIndex, *, include_type_only: bool = True, limit: int | None = 10) -> Answer:
    """Files changed often that many files depend on: score = commits × transitive dependents (014 research § R8)."""
    _check_limit(limit)
    history = ix.doc.history
    changed = {f"file:{f.path}": f for f in history.files}
    items = []
    for i in key_files(ix, include_type_only=include_type_only, limit=None).items or ():
        f = changed.get(i.node)
        if f is not None:
            score = f.commits * (i.transitive_dependents or 0)
            items.append(dataclasses.replace(i, commits=f.commits, authors=f.authors, score=score))
    items.sort(key=lambda i: (-(i.score or 0), -(i.commits or 0), -(i.transitive_dependents or 0), i.node))
    options = {"include_type_only": include_type_only, "limit": limit}
    return _answer(ix, "hotspots", None, options, items, limit, history=dataclasses.replace(history, files=()))



def _folder(path: str) -> tuple[str, ...]:
    return tuple(path.split("/")[:-1])


def _base_name(paths: list[str]) -> str:
    """The longest common folder (else the most frequent top-level folder, ties by path order; root files are `.`),
    then deeper while one subfolder holds more than half of the files (022)."""
    folders = [_folder(p) for p in paths]
    common = folders[0]
    for folder in folders[1:]:
        n = 0
        while n < min(len(common), len(folder)) and common[n] == folder[n]:
            n += 1
        common = common[:n]
    if not common:
        tops = [f[0] if f else "." for f in folders]
        counts = Counter(tops)
        best = max(counts.values())
        top = next(t for t in tops if counts[t] == best)
        if top == ".":
            return "."
        common = (top,)
    while True:
        below = Counter(f[len(common)] for f in folders if len(f) > len(common) and f[: len(common)] == common)
        if not below:
            break
        child, count = max(sorted(below.items()), key=lambda kv: kv[1])
        if count * 2 <= len(paths):
            break
        common = (*common, child)
    return "/".join(common)


def _unique(names: list[str]) -> list[str]:
    seen: Counter[str] = Counter()
    out = []
    for name in names:
        seen[name] += 1
        out.append(name if seen[name] == 1 else f"{name} · {seen[name]}")
    return out


def _component_names(groups: list[list[str]]) -> list[str]:
    return _unique([_base_name(g) for g in groups])


_PROJECT_MARKERS = frozenset({"pyproject.toml", "setup.cfg", "setup.py", "package.json"})
_TEST_FOLDERS = frozenset({"test", "tests", "__tests__"})


def _is_test(path: str) -> bool:
    """A test file by its folder or name (specs/022-components FR-002); the web UI's "Hide tests" uses the same rule."""
    *folders, name = path.split("/")
    if any(f in _TEST_FOLDERS or f.endswith(".Tests") for f in folders):
        return True
    return (name.startswith("test_") and name.endswith(".py")) or any(m in name for m in ("_test.", ".test.", ".spec."))


def _projects(ix: GraphIndex) -> list[str]:
    """Project folders, deepest first: the top and every folder with a project file in the snapshot's coverage."""
    roots = {""}
    for path in ix.coverage:
        folder, _, name = path.rpartition("/")
        if name in _PROJECT_MARKERS or name.endswith(".csproj"):
            roots.add(folder)
    return sorted(roots, key=lambda r: (-(r.count("/") + (r != "")), r))


OPEN_ABOVE = 40  # a folder with more non-test files is opened into its subfolders (specs/023-module-components)
SMALLEST = 5  # a subfolder with fewer files stays with its folder's own files
SMALLEST_AT_TOP = 3  # the same at the top of the analyzed folder, which is always opened
SPLIT_FLAT_ABOVE = 150  # a folder with more files and no subfolder to open is split by communities


def _common(nodes: list[str]) -> str:
    """The deepest folder holding all the files (`.` at the top)."""
    folders = [_folder(n.removeprefix("file:")) for n in nodes]
    common = folders[0]
    for f in folders[1:]:
        common = common[: next((i for i, (x, y) in enumerate(zip(common, f, strict=False)) if x != y), min(len(common), len(f)))]
    return "/".join(common) or "."


def _louvain(code: list[str], weights: Counter[tuple[str, str]]) -> list[list[str]]:
    """Louvain communities of the files; communities below SMALLEST files and the unlinked files form one more."""
    members = set(code)
    undirected = nx.Graph()
    undirected.add_nodes_from(code)
    for (a, b) in sorted(p for p in weights if p[0] in members and p[1] in members):
        undirected.add_edge(a, b, weight=weights[(a, b)])
    linked = undirected.subgraph(n for n in code if undirected.degree(n) > 0)
    found = nx.community.louvain_communities(linked, weight="weight", resolution=1, seed=0) if linked else []
    out = sorted((sorted(c) for c in found if len(c) >= SMALLEST), key=lambda c: c[0])
    kept = {n for c in out for n in c}
    rest = sorted(n for n in code if n not in kept)
    return out + ([rest] if rest else [])


def _folder_groups(
    code: list[str], folder: str, weights: Counter[tuple[str, str]], opened: bool
) -> list[tuple[list[str], str]]:
    """Files of one folder as components (specs/023-module-components FR-001–FR-003): kept whole up to OPEN_ABOVE
    files unless the folder is the top or the only big subfolder of the top, else opened into its subfolders."""
    if not opened and len(code) <= OPEN_ABOVE:
        return [(sorted(code), _common(code))]
    depth = folder.count("/") + 1 if folder else 0
    subs: dict[str, list[str]] = defaultdict(list)
    rest: list[str] = []
    for node in code:
        parts = node.removeprefix("file:").split("/")
        (subs[parts[depth]] if len(parts) > depth + 1 else rest).append(node)
    smallest = SMALLEST_AT_TOP if opened else SMALLEST
    big = sorted(name for name, files in subs.items() if len(files) >= smallest)
    rest += [n for name, files in subs.items() if name not in big for n in files]
    if not big:
        if len(code) <= SPLIT_FLAT_ABOVE:
            return [(sorted(code), _common(code))]
        return [(c, folder or ".") for c in _louvain(sorted(code), weights)]
    out: list[tuple[list[str], str]] = []
    for name in big:
        out += _folder_groups(subs[name], f"{folder}/{name}" if folder else name, weights, opened and len(big) == 1)
    if rest:
        out.append((sorted(rest), folder or "."))
    return out


def components(ix: GraphIndex, *, include_type_only: bool = True) -> Answer:
    """Files grouped by their folders inside each project (specs/023-module-components), by Louvain communities with a
    fixed seed only in big flat folders (specs/019-frontend research § R3), with each project's tests in a component
    of their own (specs/022-components)."""
    g = _links(ix, include_type_only)
    files = sorted(n for n in ix.nodes if n.startswith("file:"))
    weights: Counter[tuple[str, str]] = Counter()
    for source, target, data in g.edges(data=True):
        if source != target and source.startswith("file:") and target.startswith("file:"):
            weights[tuple(sorted((source, target)))] += len(data["edges"])  # type: ignore[index]
    roots = _projects(ix)
    owner = {f: next(r for r in roots if r == "" or f.removeprefix("file:").startswith(r + "/")) for f in files}
    inside: dict[str, Counter[tuple[str, str]]] = defaultdict(Counter)  # links within one project
    for (a, b), w in weights.items():
        if owner[a] == owner[b]:
            inside[owner[a]][(a, b)] = w
    named: list[tuple[list[str], str]] = []
    for root in sorted(set(owner.values())):
        own = [f for f in files if owner[f] == root]
        tests = [f for f in own if _is_test(f.removeprefix("file:"))]
        apart = set(tests)
        code = [f for f in own if f not in apart]
        if code:
            named += _folder_groups(code, root, inside[root], opened=root == "")
        if tests:
            test_project = root and _is_test(root + "/x")  # a project that is itself a test project
            named.append((tests, root if test_project else f"{root}/tests" if root else "tests"))
    named.sort(key=lambda pair: pair[0][0])
    names = _unique([b for _, b in named])
    where = {f: i for i, (c, _) in enumerate(named) for f in c}
    loops = [set(group.files) for group in cycles(ix, include_type_only=include_type_only).groups or ()]
    unresolved = {f: sum(1 for e in edges if include_type_only or not e.type_only) for f, edges in ix.unresolved.items()}
    comps = tuple(
        Component(
            f"component:{i + 1}",
            names[i],
            tuple(c),
            any(loop <= set(c) for loop in loops),
            sum(unresolved.get(f, 0) for f in c),
        )
        for i, (c, _) in enumerate(named)
    )
    imports: Counter[tuple[int, int]] = Counter()
    heuristic: Counter[tuple[int, int]] = Counter()
    routes: dict[tuple[int, int], set[tuple[str, int | None]]] = defaultdict(set)
    for source, target, data in g.edges(data=True):
        if source in where and target in where and where[source] != where[target]:
            pair = (where[source], where[target])
            imports[pair] += 1
            if ix.link(source, target, include_type_only).confidence == "heuristic":
                heuristic[pair] += 1
            routes[pair] |= {(e.target, e.route_line) for e in data["edges"] if e.type == "http_call"}
    links = tuple(
        ComponentLink(
            f"component:{a + 1}",
            f"component:{b + 1}",
            imports[(a, b)],
            heuristic[(a, b)],
            len(routes[(a, b)]),
            any(any(where[f] == a for f in loop) and any(where[f] == b for f in loop) for loop in loops),
        )
        for a, b in sorted(imports)
    )
    return Answer(
        snapshot=ix.doc.snapshot,
        question="components",
        target=None,
        options={"include_type_only": include_type_only},
        total=len(comps),
        truncated=False,
        completeness=ix.completeness,
        components=comps,
        links=links,
    )


def overview(ix: GraphIndex) -> Overview:
    """What the graph covers: languages, file statuses, node kinds and unresolved imports (006 research § R9)."""
    doc = ix.doc
    statuses = Counter(f.status for f in doc.files)
    kinds = Counter(type(n) for n in ix.nodes.values())
    return Overview(
        snapshot=doc.snapshot,
        schema_version=SCHEMA_VERSION,
        extractors=dict(sorted(doc.extractors.items())),
        languages=dict(sorted(Counter(f.language for f in doc.files if f.language is not None).items())),
        files={
            "analyzed": statuses["analyzed"],
            "detected_only": statuses["detected_only"],
            "not_code": statuses["not_code"],
            "skipped": len(doc.skipped),
        },
        nodes={
            "file": kinds[FileNode],
            "external": kinds[ExternalNode],
            "unresolved": kinds[UnresolvedNode],
            "asset": kinds[AssetNode],
            "project": kinds[ProjectNode],  # 007: .csproj files
            "solution": kinds[SolutionNode],  # 009: .sln and .slnx files
        },
        edges=len(doc.edges),
        unresolved_imports=ix.completeness.unresolved_imports,
        history=doc.history,
    )


def definitions(ix: GraphIndex, name: str, *, limit: int | None = None) -> Answer:
    """Definitions whose name, or last part after the final `.`, is exactly `name`, by path and line
    (006 research § R8). `Logger.write` is found as `write` and as `Logger.write`."""
    _check_limit(limit)
    if not name:
        raise ValueError("name must not be empty")
    matches = [
        DefinitionMatch(node.id, node.path, d.line, d.kind, d.name, d.exported_as)
        for node in ix.nodes.values()
        if isinstance(node, FileNode)
        for d in node.definitions
        if name in (d.name, d.name.rsplit(".", 1)[-1])
    ]
    matches.sort(key=lambda m: (m.path, m.line, m.name))
    shown, total, truncated = _limit(matches, limit)
    return Answer(
        snapshot=ix.doc.snapshot,
        question="definitions",
        target=None,
        options={"limit": limit, "name": name},
        total=total,
        truncated=truncated,
        definitions=tuple(shown),
        completeness=ix.completeness,
    )


# --- project level (specs/009-csharp-solutions-project-views research § R5) --------------------------------------


def project_view(ix: GraphIndex) -> ProjectView:
    if ix._project_view is None:
        ix._project_view = ProjectView(ix.nodes, ix.doc.edges)
    return ix._project_view


def _project_level(level: str, *, include_type_only: bool = True, symbol: str | None = None, follow_barrels: bool = False) -> bool:
    if level not in ("file", "project"):
        raise ValueError(f"level must be file or project, got {level!r}")
    if level == "file":
        return False
    if symbol is not None or follow_barrels or not include_type_only:
        raise ValueError("symbol, follow_barrels and include_type_only=False do not apply at project level")
    return True


def _project_of(ix: GraphIndex, target: str) -> str:
    """A `project:` id from a project id, a `.csproj` path, or a C# file (its owning project)."""
    view = project_view(ix)
    try:
        node = resolve(ix, target)
    except NodeNotFound as exc:
        if exc.status in ("ambiguous", "invalid_path"):
            raise
        node = None
    if node is not None and node.startswith("project:"):
        return node
    if node is not None and view.file_project.get(node):
        return view.file_project[node]  # type: ignore[return-value]
    raise NodeNotFound(target, "not_a_project", f"{target} is not a project")


def _project_link(link: ProjectLink) -> Link:
    return Link(
        source=link.source,
        target=link.target,
        edges=link.evidence or link.declared,
        confidence=link.confidence,
        type_only=False,
        declared=link.declared,
    )


def _project_item(node: str, chain: tuple[ProjectLink, ...], distance: int | None = None) -> Item:
    links = tuple(_project_link(link) for link in chain)
    return Item(
        node=node,
        kind=_kind(node),
        chain=links,
        confidence=weakest(link.confidence for link in links),
        distance=distance,
        declared_only=len(chain) == 1 and chain[0].declared_only,
    )


def _project_neighbours(ix: GraphIndex, target: str, question: Question, limit: int | None) -> Answer:
    view = project_view(ix)
    node = _project_of(ix, target)
    if question == "dependencies":
        pairs = [(node, other) for other in sorted(view.graph.successors(node))]
        items = [_project_item(other, (view.links[(node, other)],)) for _, other in pairs]
        unresolved = ix.unresolved.get(node, ())
        return _answer(ix, question, node, {"level": "project", "limit": limit}, items, limit, unresolved=unresolved)
    items = [_project_item(other, (view.links[(other, node)],)) for other in sorted(view.graph.predecessors(node))]
    return _answer(ix, question, node, {"level": "project", "limit": limit}, items, limit)


def _project_impact(ix: GraphIndex, target: str, max_depth: int | None, limit: int | None) -> Answer:
    view = project_view(ix)
    node = _project_of(ix, target)
    g = view.code_graph
    distance = {node: 0}
    level = [node]
    depth = 0
    while level and (max_depth is None or depth < max_depth):
        depth += 1
        level = sorted({dep for n in level for dep in g.predecessors(n) if dep not in distance})
        for dep in level:
            distance[dep] = depth
    cut = max_depth is not None and any(dep not in distance for n in level for dep in g.predecessors(n))
    items = []
    for dep in sorted((n for n in distance if n != node), key=lambda n: (distance[n], n)):
        chain = []
        current = dep
        while current != node:
            nxt = min(s for s in g.successors(current) if distance.get(s) == distance[current] - 1)
            chain.append(view.links[(current, nxt)])
            current = nxt
        items.append(_project_item(dep, tuple(chain), distance[dep]))
    options = {"level": "project", "limit": limit, "max_depth": max_depth}
    return _answer(ix, "impact", node, options, items, limit, cut=cut)


def _project_cycles(ix: GraphIndex, limit: int | None) -> Answer:
    view = project_view(ix)
    g = view.code_graph
    groups = []
    for members in _loops(g):
        path = _shortest_cycle(g, members[0], set(members))
        cycle = tuple(_project_link(view.links[(a, b)]) for a, b in zip(path, path[1:] + path[:1], strict=True))
        groups.append(CycleGroup(files=members, cycle=cycle, type_only=False, confidence=weakest(link.confidence for link in cycle)))
    shown, total, truncated = _limit(groups, limit)
    return Answer(
        snapshot=ix.doc.snapshot,
        question="cycles",
        target=None,
        options={"level": "project", "limit": limit},
        total=total,
        truncated=truncated,
        groups=tuple(shown),
        completeness=ix.completeness,
    )


def projects(ix: GraphIndex) -> Answer:
    """Every C# project with its solutions, size, declared references, packages and code-level neighbours, plus an
    entry for C# files without a project (research § R6)."""
    view = project_view(ix)
    solutions: dict[str, set[str]] = defaultdict(set)
    references: dict[str, set[str]] = defaultdict(set)
    for e in ix.doc.edges:
        if e.type == "solution_member" and e.confidence != "unresolved":
            solutions[e.target].add(e.source)
        elif e.type == "project_reference" and e.confidence != "unresolved":
            references[e.source].add(e.target)
    summaries = []
    for project in view.projects:
        packages = sorted(t for (s, t) in view.links if s == project and t.startswith("ext:nuget:"))
        summaries.append(
            ProjectSummary(
                project=project,
                path=project.removeprefix("project:"),
                files=len(view.files_of(project)),
                solutions=tuple(sorted(solutions[project])),
                references=tuple(sorted(references[project])),
                packages=tuple(packages),
                uses=tuple(sorted(view.code_graph.successors(project))),
                used_by=tuple(sorted(view.code_graph.predecessors(project))),
            )
        )
    loose = len(view.files_of(None))
    if loose:
        summaries.append(ProjectSummary(project=None, path=None, files=loose))
    return Answer(
        snapshot=ix.doc.snapshot,
        question="projects",
        target=None,
        options={},
        total=len(summaries),
        truncated=False,
        completeness=ix.completeness,
        projects=tuple(summaries),
    )
