"""Pieces of a stored snapshot: one per definition, a header per analyzed file, Markdown sections and text windows
(specs/023-semantic-search research R2, data-model.md § Piece)."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from graphora.graph.model import FileNode, GraphDocument
from graphora.search.limits import (
    MAX_HEADER_LINES,
    MAX_PIECE_LINES,
    MAX_PIECES,
    MAX_SECTION_LINES,
    MAX_WINDOWS_PER_FILE,
    WINDOW_LINES,
)
from graphora.search.terms import piece_terms

Kind = Literal["header", "definition", "section", "text"]
KIND_ORDER = {"header": 0, "definition": 1, "section": 2, "text": 3}
LOCK_FILES = frozenset(
    {
        "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "uv.lock", "poetry.lock", "Cargo.lock",
        "composer.lock", "Gemfile.lock", "go.sum", "packages.lock.json",
    }
)
_HEADING = re.compile(r"^ {0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
_FENCE = re.compile(r"^ {0,3}(```|~~~)")


@dataclass(frozen=True)
class Piece:
    ord: int
    path: str
    start_line: int
    end_line: int
    kind: Kind
    name: str | None
    definition_line: int | None
    empty: bool
    terms: str
    text_sha256: str


@dataclass(frozen=True)
class ChunkStats:
    files_indexed: int
    files_skipped: int
    lexical: Literal["available", "partial"]


@dataclass(frozen=True)
class _Span:
    start: int
    end: int
    kind: Kind
    name: str | None = None
    definition_line: int | None = None
    empty: bool = False


def _windows(start: int, end: int, limit: int) -> list[_Span]:
    return [_Span(s, min(s + WINDOW_LINES - 1, end), "text") for s in range(start, end + 1, WINDOW_LINES)][:limit]


def _code_spans(node: FileNode, count: int) -> list[_Span]:
    lines = sorted({d.line for d in node.definitions})
    by_line: dict[int, list[str]] = {}
    for d in node.definitions:
        by_line.setdefault(d.line, []).append(d.name)
    first = lines[0] if lines else None
    if first is None:
        header_end = min(count, MAX_HEADER_LINES)
    else:
        header_end = min(first - 1, MAX_HEADER_LINES)
    spans = [_Span(1, header_end, "header") if header_end >= 1 else _Span(1, 1, "header", empty=True)]
    if first is None:
        spans += _windows(header_end + 1, count, MAX_WINDOWS_PER_FILE)
        return spans
    for i, line in enumerate(lines):
        nxt = lines[i + 1] - 1 if i + 1 < len(lines) else count
        end = max(line, min(nxt, line + MAX_PIECE_LINES - 1, count))
        for name in sorted(by_line[line]):
            spans.append(_Span(line, end, "definition", name, line))
    return spans


def _sections(lines: tuple[str, ...]) -> list[_Span]:
    starts: list[tuple[int, str | None]] = []
    fenced = False
    for n, text in enumerate(lines, start=1):
        if _FENCE.match(text):
            fenced = not fenced
            continue
        m = None if fenced else _HEADING.match(text)
        if m:
            starts.append((n, m.group(2) or None))
    if not starts or starts[0][0] != 1:
        starts.insert(0, (1, None))
    spans: list[_Span] = []
    for i, (start, name) in enumerate(starts):
        end = starts[i + 1][0] - 1 if i + 1 < len(starts) else len(lines)
        if end < start:
            continue
        for s in range(start, end + 1, MAX_SECTION_LINES):
            spans.append(_Span(s, min(s + MAX_SECTION_LINES - 1, end), "section", name))
    return spans


def _spans(path: str, lines: tuple[str, ...], node: FileNode | None) -> list[_Span]:
    if node is not None:
        return _code_spans(node, len(lines))
    if not lines:
        return []
    if path.lower().endswith((".md", ".mdx")):
        return _sections(lines)
    return _windows(1, len(lines), MAX_WINDOWS_PER_FILE)


def pieces(doc: GraphDocument, texts: Mapping[str, tuple[str, ...]]) -> tuple[tuple[Piece, ...], ChunkStats]:
    """All pieces of the stored texts in the fixed order: path, first line, kind, name. Files are cut whole at
    MAX_PIECES; lock files are skipped."""
    analyzed = {f.path for f in doc.files if f.status == "analyzed"}
    nodes = {n.path: n for n in doc.nodes if isinstance(n, FileNode) and n.path in analyzed}
    out: list[tuple[str, _Span]] = []
    indexed = skipped = 0
    cut = False
    for path in sorted(texts):
        if path.rsplit("/", 1)[-1] in LOCK_FILES:
            skipped += 1
            continue
        spans = _spans(path, texts[path], nodes.get(path))
        if not spans:
            continue
        if len(out) + len(spans) > MAX_PIECES:
            skipped += 1
            cut = True
            continue
        out.extend((path, s) for s in spans)
        indexed += 1
    out.sort(key=lambda ps: (ps[0], ps[1].start, KIND_ORDER[ps[1].kind], ps[1].name or ""))
    result = []
    for n, (path, s) in enumerate(out):
        body = () if s.empty else texts[path][s.start - 1 : s.end]
        text = "\n".join(body)
        result.append(
            Piece(
                ord=n,
                path=path,
                start_line=s.start,
                end_line=s.end,
                kind=s.kind,
                name=s.name,
                definition_line=s.definition_line,
                empty=s.empty,
                terms=piece_terms(s.name, path, body),
                text_sha256=hashlib.sha256(f"{path}\n{s.start}\n{text}".encode()).hexdigest(),
            )
        )
    return tuple(result), ChunkStats(indexed, skipped, "partial" if cut else "available")
