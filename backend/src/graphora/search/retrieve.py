"""One search over a stored snapshot: lexical and semantic ranking, fusion, anchors, citations and graph neighbours
(specs/023-semantic-search research R3, R7, R8, data-model.md § Hit, § SearchAnswer)."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

import numpy as np

from graphora.search.limits import (
    DEFAULT_LIMIT,
    FUSE_TOP,
    MAX_LIMIT,
    MAX_QUERY_CHARS,
    RRF_K,
    SNIPPET_CHARS,
    SNIPPET_LINES,
)
from graphora.search.loaded import LoadedIndex, cached, is_stale
from graphora.search.results import Hit, SearchAnswer
from graphora.search.terms import query_terms, tokens
from graphora.verify import Claim
from graphora.verify.text_checks import has_name

if TYPE_CHECKING:
    from graphora.mcp.served import Served
    from graphora.store import StoredPiece

NEEDS_STORE = "search needs a stored snapshot"
NOT_INDEXED = "not indexed"
_WORD = re.compile(r"\w+")

# Builds the query embedder for an index's model; replaced in tests. Returns None when no model can be used,
# with the reason in the second element.
EmbedderFactory = Callable[[str], Any]


def check_query(query: Any) -> str:
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must not be empty")
    q = query.strip()
    if len(q) > MAX_QUERY_CHARS:
        raise ValueError(f"query must be at most {MAX_QUERY_CHARS} characters")
    return q


def check_limit(limit: Any) -> int:
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_LIMIT:
        raise ValueError(f"limit must be between 1 and {MAX_LIMIT}")
    return limit


def _notes(index: LoadedIndex, configured_model: str | None) -> list[str]:
    h = index.header
    notes: list[str] = []
    if h.lexical == "partial":
        notes.append(f"index is partial: piece limit reached, {h.files_skipped} files not indexed")
    if h.semantic == "not_available":
        notes.append(f"semantic search not available: {h.reason}")
    elif h.semantic == "embedding":
        notes.append("semantic index is being built")
    elif h.semantic == "partial":
        notes.append(f"index is partial: {h.embedded} of {h.pieces} pieces embedded ({h.reason})")
    if is_stale(h, configured_model):
        built = h.chunker if h.chunker != _current_chunker() else (h.embed_model or "no embedding model")
        notes.append(f"index is stale: built with {built}")
    return notes


def _current_chunker() -> str:
    from graphora.search import CHUNKER_VERSION

    return CHUNKER_VERSION


def _semantic(index: LoadedIndex, query: str, embed_query: Callable[[str], list[float]]) -> list[int]:
    """Piece ords of the FUSE_TOP most similar vectors; similarities rounded to 6 decimals, ties by path, line."""
    assert index.matrix is not None and index.matrix_ords is not None
    q = np.asarray(embed_query(query), dtype=np.float32)
    norm = float(np.linalg.norm(q))
    if norm == 0.0 or q.shape[0] != index.matrix.shape[1]:
        raise ValueError("the query vector does not fit the index")
    sims = np.round(index.matrix @ (q / norm), 6)
    pieces = index.pieces
    order = sorted(
        range(len(sims)),
        key=lambda i: (-float(sims[i]), pieces[int(index.matrix_ords[i])].path,
                       pieces[int(index.matrix_ords[i])].start_line, int(index.matrix_ords[i])),
    )
    return [int(index.matrix_ords[i]) for i in order[:FUSE_TOP]]


def fuse(lexical: list[int], semantic: list[int], pieces: list[StoredPiece]) -> list[tuple[int, float, str]]:
    """Reciprocal rank fusion (k = RRF_K): (ord, score, found), by score rounded to 9 decimals, path, line, ord."""
    ranks: dict[int, list[int | None]] = {}
    for r, o in enumerate(lexical, start=1):
        ranks.setdefault(o, [None, None])[0] = r
    for r, o in enumerate(semantic, start=1):
        ranks.setdefault(o, [None, None])[1] = r
    out = []
    for o, (lr, sr) in ranks.items():
        score = sum(1 / (RRF_K + r) for r in (lr, sr) if r is not None)
        found = "both" if lr and sr else "lexical" if lr else "semantic"
        out.append((o, round(score, 9), found))
    out.sort(key=lambda t: (-t[1], pieces[t[0]].path, pieces[t[0]].start_line, t[0]))
    return out


def _anchor(lines: tuple[str, ...], piece: StoredPiece, matched: list[str]) -> tuple[int, str] | None:
    """The first line of the piece holding the highest-weighted matched term as a whole name, else the first line
    with a name of 3 or more characters (research R3)."""
    span = range(piece.start_line, min(piece.end_line, len(lines)) + 1)
    for term in matched:
        for n in span:
            for word in _WORD.findall(lines[n - 1]):
                if term in tokens(word) and has_name(lines[n - 1], word):
                    return n, word
    for n in span:
        for word in _WORD.findall(lines[n - 1]):
            if len(word) >= 3 and any(c.isalpha() for c in word) and has_name(lines[n - 1], word):
                return n, word
    return None


def _snippet(lines: tuple[str, ...], piece: StoredPiece, around: int | None) -> tuple[tuple[int, str], ...]:
    if piece.empty or not lines:
        return ()
    last = min(piece.end_line, len(lines))
    first = piece.start_line if piece.kind == "definition" or around is None else max(piece.start_line, around - 2)
    end = min(last, first + SNIPPET_LINES - 1)
    return tuple((n, lines[n - 1][:SNIPPET_CHARS]) for n in range(first, end + 1))


def _hit(rank: int, piece: StoredPiece, found: str, score: float, qterms: list[str], index: LoadedIndex,
         lines: tuple[str, ...], snapshot: str) -> Hit:
    own = index.terms[piece.ord]
    matched = sorted(t for t in qterms if t in own)
    by_weight = sorted(matched, key=lambda t: (-index.bm25.idf(t), t))
    anchor = _anchor(lines, piece, by_weight) if lines else None
    if piece.kind == "definition" and piece.name and piece.definition_line:
        citation = Claim("definition", "", snapshot, path=piece.path, line=piece.definition_line, symbol=piece.name)
    elif anchor is not None:
        citation = Claim("mention", "", snapshot, path=piece.path, line=anchor[0], symbol=anchor[1])
    else:
        citation = None
    return Hit(
        rank=rank, path=piece.path, start_line=piece.start_line, end_line=piece.end_line, kind=piece.kind,
        name=piece.name, found=found, score=score, matched=tuple(matched),
        snippet=_snippet(lines, piece, None if anchor is None else anchor[0]), citation=citation,
    )


def retrieve(
    served: Served,
    query: str,
    limit: int = DEFAULT_LIMIT,
    expand: bool = True,
    *,
    configured_model: str | None = None,
    embedder_factory: EmbedderFactory | None = None,
    lexical_on: bool = True,
    semantic_on: bool = True,
) -> SearchAnswer:
    """Search the snapshot of `served`. Raises ValueError for a bad query or limit; a missing index is an answer."""
    q = check_query(query)
    limit = check_limit(limit)
    base = dict(snapshot=served.snapshot, repository=served.repository, query=q, limit=limit, expand=bool(expand))
    if served.store is None or served.repository is None:
        return SearchAnswer(**base, mode="lexical", status="not_available", reason=NEEDS_STORE)
    index = cached(served.store, served.repository, served.snapshot, served.cache)
    if index is None:
        return SearchAnswer(**base, mode="lexical", status="not_available", reason=NOT_INDEXED)

    notes = _notes(index, configured_model)
    qterms = query_terms(q)
    unknown = [t for t in qterms if not index.bm25.known(t)]
    if unknown:
        notes.append("query terms not in the index: " + ", ".join(unknown))
    lexical = [o for o, _ in index.bm25.rank(qterms, FUSE_TOP)] if lexical_on else []  # off only in evaluation

    semantic: list[int] = []
    mode = "lexical"
    if semantic_on and index.header.semantic == "available" and index.matrix is not None:
        embed_query, why = _query_embedder(index.header.embed_model, embedder_factory)
        if embed_query is None:
            notes.append(f"semantic search not available: {why}")
        else:
            try:
                semantic = _semantic(index, q, embed_query)
                mode = "hybrid"
            except Exception as exc:  # the model failed at query time: still answer lexically
                notes.append(f"semantic search not available: {_reason(exc)}")

    fused = fuse(lexical, semantic, index.pieces)
    texts: dict[str, tuple[str, ...]] = {}
    hits = []
    for rank, (o, score, found) in enumerate(fused[:limit], start=1):
        piece = index.pieces[o]
        if piece.path not in texts:
            found_text = served.store.get_file(served.repository, served.snapshot, piece.path)
            texts[piece.path] = found_text.lines if found_text is not None and found_text.has_text else ()
        hits.append(_hit(rank, piece, found, score, qterms, index, texts[piece.path], served.snapshot))
    if expand:
        from graphora.search.expand import expand_hits

        hits = expand_hits(served, hits)
    return SearchAnswer(
        **base, mode=mode, status="available", notes=tuple(sorted(notes)), total=len(fused),
        truncated=len(fused) > limit, hits=tuple(hits),
    )


def _query_embedder(setting: str, factory: EmbedderFactory | None) -> tuple[Callable[[str], list[float]] | None, str]:
    if factory is None:
        from graphora.search.embed import query_embedder

        factory = query_embedder
    try:
        embedder = factory(setting)
    except Exception as exc:
        return None, _reason(exc)
    return embedder.embed_query, ""


def _reason(exc: BaseException) -> str:
    message = getattr(exc, "message", None) or str(exc) or type(exc).__name__
    return message.strip().splitlines()[0][:200]
