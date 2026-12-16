"""Answer types for graph queries, canonical JSON and readable text (specs/004-graph-queries data-model.md,
contracts/answers.md)."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any, Literal

from graphora.graph.model import Edge, History
from graphora.graph.serialize import _edge_dict, history_dict

LinkConfidence = Literal["resolved", "heuristic"]
Question = Literal[
    "dependencies",
    "dependents",
    "impact",
    "neighbors",
    "cycles",
    "key_files",
    "definitions",
    "projects",
    "hotspots",
    "components",
    "change_impact",
]


def strongest(confidences: Iterable[str]) -> LinkConfidence:
    """A link is a fact if any of its edges is resolved (research § R4)."""
    return "resolved" if "resolved" in set(confidences) else "heuristic"


def weakest(confidences: Iterable[str]) -> LinkConfidence:
    """A chain is only as sure as its least sure link (research § R4)."""
    return "heuristic" if "heuristic" in set(confidences) else "resolved"


@dataclass(frozen=True)
class Link:
    source: str
    target: str
    edges: tuple[Edge, ...]
    confidence: LinkConfidence
    type_only: bool
    via: tuple[Edge, ...] = ()
    declared: tuple[Edge, ...] = ()  # 009: project level, the declared project or package reference

    def to_dict(self) -> dict[str, Any]:
        out = {
            "source": self.source,
            "target": self.target,
            "confidence": self.confidence,
            "type_only": self.type_only,
            "edges": [_edge_dict(e) for e in self.edges],
            "via": [_edge_dict(e) for e in self.via],
        }
        if self.declared:
            out["declared"] = [_edge_dict(e) for e in self.declared]
        return out


@dataclass(frozen=True)
class Item:
    node: str
    kind: str
    chain: tuple[Link, ...] = ()
    confidence: LinkConfidence = "resolved"
    type_only: bool = False
    distance: int | None = None
    transitive_dependents: int | None = None
    direct_dependents: int | None = None
    declared_only: bool = False  # 009: a declared reference that no code uses
    commits: int | None = None  # 014: hotspots only
    authors: int | None = None
    score: int | None = None

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "node": self.node,
            "kind": self.kind,
            "confidence": self.confidence,
            "type_only": self.type_only,
            "chain": [link.to_dict() for link in self.chain],
        }
        if self.distance is not None:
            out["distance"] = self.distance
        if self.transitive_dependents is not None:
            out["transitive_dependents"] = self.transitive_dependents
        if self.direct_dependents is not None:
            out["direct_dependents"] = self.direct_dependents
        if self.declared_only:
            out["declared_only"] = True
        for name in ("commits", "authors", "score"):
            if getattr(self, name) is not None:
                out[name] = getattr(self, name)
        return out


@dataclass(frozen=True)
class CycleCut:
    """The links suggested for removal: `exact` minimum set, or `greedy` (specs/019-frontend research § R4)."""

    method: Literal["exact", "greedy"]
    links: tuple[Link, ...]

    def to_dict(self) -> dict[str, Any]:
        return {"method": self.method, "links": [link.to_dict() for link in self.links]}


@dataclass(frozen=True)
class CycleGroup:
    files: tuple[str, ...]
    cycle: tuple[Link, ...]
    type_only: bool
    confidence: LinkConfidence
    suggested_cut: CycleCut | None = None  # 019: file level only

    def to_dict(self) -> dict[str, Any]:
        out = {
            "files": list(self.files),
            "cycle": [link.to_dict() for link in self.cycle],
            "type_only": self.type_only,
            "confidence": self.confidence,
        }
        if self.suggested_cut is not None:
            out["suggested_cut"] = self.suggested_cut.to_dict()
        return out


@dataclass(frozen=True)
class Completeness:
    unresolved_imports: int
    not_analyzed_files: int
    files_with_errors: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "unresolved_imports": self.unresolved_imports,
            "not_analyzed_files": self.not_analyzed_files,
            "files_with_errors": self.files_with_errors,
        }


@dataclass(frozen=True)
class DefinitionMatch:
    """A definition found by name (specs/006-mcp-server data-model.md § DefinitionMatch)."""

    file: str
    path: str
    line: int
    kind: str
    name: str
    exported_as: tuple[str, ...] | None = None

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"file": self.file, "path": self.path, "line": self.line, "kind": self.kind, "name": self.name}
        if self.exported_as is not None:
            out["exported_as"] = sorted(set(self.exported_as))
        return out


@dataclass(frozen=True)
class ProjectSummary:
    """One project of the snapshot (specs/009-csharp-solutions-project-views data-model.md § Projects answer entry).
    `project` is None for the entry that counts C# files without a project."""

    project: str | None
    path: str | None
    files: int
    solutions: tuple[str, ...] = ()
    references: tuple[str, ...] = ()
    packages: tuple[str, ...] = ()
    uses: tuple[str, ...] = ()
    used_by: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "project": self.project,
            "path": self.path,
            "files": self.files,
            "solutions": list(self.solutions),
            "references": list(self.references),
            "packages": list(self.packages),
            "uses": list(self.uses),
            "used_by": list(self.used_by),
        }


@dataclass(frozen=True)
class Component:
    """A group of files found by community detection (specs/019-frontend data-model.md)."""

    id: str
    name: str
    files: tuple[str, ...]
    has_cycle: bool
    unresolved: int = 0  # imports of its files that point nowhere: why a component may show no links

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "files": list(self.files),
            "file_count": len(self.files),
            "has_cycle": self.has_cycle,
            "unresolved": self.unresolved,
        }


@dataclass(frozen=True)
class ComponentLink:
    source: str
    target: str
    imports: int
    heuristic: int
    http: int  # routes called across the link, one per route however many calls
    in_cycle: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "target": self.target,
            "imports": self.imports,
            "heuristic": self.heuristic,
            "http": self.http,
            "in_cycle": self.in_cycle,
        }


@dataclass(frozen=True)
class Answer:
    """`None` marks a field the question does not use; it is left out of the JSON (contracts/answers.md)."""

    snapshot: str
    question: Question
    target: str | None
    options: dict[str, Any]
    total: int
    truncated: bool
    items: tuple[Item, ...] | None = None
    incoming: tuple[Item, ...] | None = None
    outgoing: tuple[Item, ...] | None = None
    unresolved: tuple[Edge, ...] | None = None
    groups: tuple[CycleGroup, ...] | None = None
    cut: bool | None = None
    completeness: Completeness | None = None
    definitions: tuple[DefinitionMatch, ...] | None = None
    projects: tuple[ProjectSummary, ...] | None = None
    history: History | None = None
    components: tuple[Component, ...] | None = None  # 019
    links: tuple[ComponentLink, ...] | None = None
    changed: tuple[str, ...] | None = None  # 024: change_impact only
    not_in_graph: tuple[tuple[str, str], ...] | None = None  # (path as given, why it has no node)
    tests: tuple[str, ...] | None = None

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "snapshot": self.snapshot,
            "question": self.question,
            "target": self.target,
            "options": dict(self.options),
            "total": self.total,
            "truncated": self.truncated,
        }
        for name in ("items", "incoming", "outgoing", "groups", "definitions", "projects", "components", "links"):
            value = getattr(self, name)
            if value is not None:
                out[name] = [x.to_dict() for x in value]
        if self.unresolved is not None:
            out["unresolved"] = [_edge_dict(e) for e in self.unresolved]
        if self.changed is not None:
            out["changed"] = list(self.changed)
        if self.not_in_graph is not None:
            out["not_in_graph"] = [{"path": path, "status": status} for path, status in self.not_in_graph]
        if self.tests is not None:
            out["tests"] = list(self.tests)
        if self.cut is not None:
            out["cut"] = self.cut
        if self.completeness is not None:
            out["completeness"] = self.completeness.to_dict()
        if self.history is not None:
            out["history"] = history_dict(self.history, files=False)
        return out


@dataclass(frozen=True)
class Overview:
    """What a graph covers (specs/006-mcp-server data-model.md § Overview)."""

    snapshot: str
    schema_version: int
    extractors: dict[str, str]
    languages: dict[str, int]
    files: dict[str, int]
    nodes: dict[str, int]
    edges: int
    unresolved_imports: int
    history: History | None = None  # 014

    def to_dict(self) -> dict[str, Any]:
        out = {
            "snapshot": self.snapshot,
            "schema_version": self.schema_version,
            "extractors": dict(self.extractors),
            "languages": dict(self.languages),
            "files": dict(self.files),
            "nodes": dict(self.nodes),
            "edges": self.edges,
            "unresolved_imports": self.unresolved_imports,
        }
        if self.history is not None:
            out["history"] = {"status": self.history.status, "reason": self.history.reason}
        return out


def dumps(answer: Answer | Overview) -> bytes:
    text = json.dumps(answer.to_dict(), sort_keys=True, ensure_ascii=False, indent=2)
    return (text + "\n").encode("utf-8")


def _name(node_id: str) -> str:
    """`file:a.py` and `asset:x.css` read as paths; `ext:npm:react` as `npm:react`."""
    return node_id.partition(":")[2]


def _chain_text(chain: tuple[Link, ...]) -> str:
    """`a.py:3 → b.py:7 → target.py`; a barrel link adds its re-export lines (`app.ts:1 → index.ts:2 → Card.tsx`)."""
    steps = []
    for link in chain:
        first = link.edges[0]  # at project level the edge starts in a file of the source project
        more = f" (+{len(link.edges) - 1} more)" if link.source.startswith("project:") and len(link.edges) > 1 else ""
        steps.append(f"{_name(first.source)}:{first.line}{more}")
        steps += [f"{_name(e.source)}:{e.line}" for e in link.via]
    return " → ".join(steps + [_name(chain[-1].target)])


def _marks(item: Item) -> str:
    declared = " (declared, not used by code)" if item.declared_only else ""
    return (" (likely)" if item.confidence == "heuristic" else "") + (" (type-only)" if item.type_only else "") + declared


def _item_lines(answer: Answer) -> list[str]:
    lines = []
    for item in answer.items or ():
        distance = f"  [{item.distance}]" if item.distance is not None else ""
        lines.append(f"{_name(item.node)}{distance}  {_chain_text(item.chain)}{_marks(item)}")
    for e in answer.unresolved or ():
        reference = e.target.split(":", 2)[2]
        lines.append(f"line {e.line}: {reference} (unresolved: {e.reason})")
    return lines


def _change_impact_lines(answer: Answer) -> list[str]:
    lines = [f"changed: {_name(node)}" for node in answer.changed or ()]
    lines += [f"not in the graph: {path} ({status})" for path, status in answer.not_in_graph or ()]
    lines += _item_lines(answer)
    lines += [f"test to run: {_name(node)}" for node in answer.tests or ()]
    return lines


def _neighbor_lines(answer: Answer) -> list[str]:
    lines = ["imports:"]
    lines += [f"  {_chain_text(i.chain)}{_marks(i)}" for i in answer.outgoing or ()]
    lines.append("imported by:")
    lines += [f"  {_chain_text(i.chain)}{_marks(i)}" for i in answer.incoming or ()]
    return lines + _item_lines(answer)


def _key_file_lines(answer: Answer) -> list[str]:
    return [
        f"{_name(i.node)}  transitive {i.transitive_dependents}  direct {i.direct_dependents}" for i in answer.items or ()
    ]


def _hotspot_lines(answer: Answer) -> list[str]:
    return [
        f"{_name(i.node)}  score {i.score}  commits {i.commits}  authors {i.authors}  "
        f"transitive {i.transitive_dependents}  direct {i.direct_dependents}"
        for i in answer.items or ()
    ]


def history_line(h: History) -> str:
    """One line on what the hotspot numbers are based on (contracts/interfaces.md)."""
    if h.status == "not_available":
        return f"history: not available ({'skipped by request' if h.reason == 'skipped' else h.reason})"
    day = lambda stamp: (stamp or "")[:10]  # noqa: E731
    if h.status == "partial":
        line = f"history: partial (time limit), {h.commits_read} commits read back to {day(h.oldest)}"
    elif h.commits_read == 0:
        line = f"history: no commits in the window from {day(h.window_start)}"
    else:
        line = f"history: {h.commits_read} commits from {day(h.oldest)} to {day(h.newest)} (window from {day(h.window_start)})"
    if h.merges_skipped:
        line += f", {h.merges_skipped} merges not counted"
    if h.local_changes:
        line += "; uncommitted changes not counted"
    if h.shallow_skipped:
        line += f"; {h.shallow_skipped} commits not counted (shallow history)"
    return line


def _group_lines(answer: Answer) -> list[str]:
    lines = []
    for n, group in enumerate(answer.groups or (), start=1):
        marks = (" (likely)" if group.confidence == "heuristic" else "") + (" (type-only)" if group.type_only else "")
        lines.append(f"cycle {n}: {', '.join(_name(f) for f in group.files)}{marks}")
        lines.append(f"  {_chain_text(group.cycle)}")
        if group.suggested_cut is not None:
            cut = ", ".join(f"{_name(link.edges[0].source)}:{link.edges[0].line} → {_name(link.target)}" for link in group.suggested_cut.links)
            lines.append(f"  suggested cut ({group.suggested_cut.method}): {cut}")
    return lines


def _component_lines(answer: Answer) -> list[str]:
    names = {c.id: c.name for c in answer.components or ()}
    lines = [f"{c.name}  {_files(len(c.files))}{'  cycle' if c.has_cycle else ''}" for c in answer.components or ()]
    if answer.links:
        lines.append("links:")
    for link in answer.links or ():
        heuristic = f"  heuristic {link.heuristic}" if link.heuristic else ""
        cycle = "  cycle" if link.in_cycle else ""
        lines.append(f"  {names[link.source]} → {names[link.target]}  imports {link.imports}{heuristic}{cycle}")
    return lines


def _definition_lines(answer: Answer) -> list[str]:
    lines = []
    for d in answer.definitions or ():
        exported = f"  exported as {', '.join(sorted(set(d.exported_as)))}" if d.exported_as else ""
        lines.append(f"{d.path}:{d.line}  {d.kind}  {d.name}{exported}")
    return lines


def _files(count: int) -> str:
    return f"{count} file" if count == 1 else f"{count} files"


def _project_lines(answer: Answer) -> list[str]:
    lines = []
    for p in answer.projects or ():
        if p.project is None:
            lines.append(f"(no project)  {_files(p.files)}")
            continue
        solutions = ", ".join(_name(s) for s in p.solutions) or "no solution"
        lines.append(f"{p.path}  {_files(p.files)}  in {solutions}")
        for label, ids in (("references", p.references), ("packages", p.packages), ("uses", p.uses), ("used by", p.used_by)):
            if ids:
                lines.append(f"  {label}: {', '.join(_name(i) for i in ids)}")
    return lines


def _header(answer: Answer) -> list[str]:
    target = f" {_name(answer.target)}" if answer.target else ""
    if answer.question == "definitions":
        target = f" {answer.options['name']}"
    return [f"{answer.question}{target} @ {answer.snapshot}"]


_RENDERERS: dict[str, Callable[[Answer], list[str]]] = {
    "projects": _project_lines,
    "dependencies": _item_lines,
    "dependents": _item_lines,
    "impact": _item_lines,
    "cycles": _group_lines,
    "neighbors": _neighbor_lines,
    "key_files": _key_file_lines,
    "definitions": _definition_lines,
    "hotspots": _hotspot_lines,
    "components": _component_lines,
    "change_impact": _change_impact_lines,
}


def _footer(answer: Answer) -> list[str]:
    lines = [] if answer.history is None else [history_line(answer.history)]
    lines.append(f"total: {answer.total}")
    if answer.truncated:
        lines.append(f"truncated (limit {answer.options.get('limit')})")
    if answer.cut:
        lines.append(f"cut at depth {answer.options.get('max_depth')}")
    if answer.completeness is not None:
        c = answer.completeness
        lines.append(
            f"completeness: {c.unresolved_imports} unresolved imports, {c.not_analyzed_files} files not analyzed, "
            f"{c.files_with_errors} files with errors"
        )
    return lines


def _overview_text(o: Overview) -> str:
    def pairs(values: dict[str, Any]) -> str:
        return ", ".join(f"{k} {v}" for k, v in sorted(values.items())) or "none"

    f, n = o.files, o.nodes
    lines = [
        f"overview @ {o.snapshot}",
        f"schema {o.schema_version}, extractors: {pairs(o.extractors)}",
        f"languages: {pairs(o.languages)}",
        f"files: {f['analyzed']} analyzed, {f['detected_only']} detected only, {f['not_code']} not code, "
        f"{f['skipped']} skipped",
        f"nodes: {n['file']} file, {n['external']} external, {n['unresolved']} unresolved, {n['asset']} asset, "
        f"{n['project']} project, {n['solution']} solution",
        f"edges: {o.edges} ({o.unresolved_imports} unresolved imports)",
    ]
    if o.history is not None:
        h = o.history
        lines.append(f"history: not available ({h.reason})" if h.status == "not_available" else f"history: {h.status}")
    return "\n".join(lines) + "\n"


def render_text(answer: Answer | Overview) -> str:
    if isinstance(answer, Overview):
        return _overview_text(answer)
    body = _RENDERERS[answer.question](answer) if answer.question in _RENDERERS else []
    return "\n".join(_header(answer) + body + _footer(answer)) + "\n"
