"""Building the search index of a stored snapshot: lexical first, embeddings after (specs/023-semantic-search
research R9, data-model.md § Semantic state rules). Indexing never raises into the analysis that triggered it."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from graphora.search import CHUNKER_VERSION
from graphora.search.chunk import pieces
from graphora.search.limits import EMBED_SECONDS
from graphora.store import SearchHeader

if TYPE_CHECKING:
    from graphora.graph.model import GraphDocument
    from graphora.store import Store


@dataclass(frozen=True)
class IndexReport:
    pieces: int
    files: int
    mode: str
    semantic: str
    reason: str | None
    embed_model: str
    dimensions: int | None

    def line(self) -> str:
        """The one line `graphora index` and `analyze --store` print (contracts/interfaces.md § CLI)."""
        head = f"indexed {self.pieces:,} pieces of {self.files:,} files"
        if self.mode == "hybrid":
            return f"{head} (hybrid, {self.embed_model}, {self.dimensions} dims)"
        if self.semantic == "partial":
            return f"{head} (lexical: semantic search partial: {self.reason})"
        return f"{head} (lexical: semantic search not available: {self.reason})"

    def to_dict(self) -> dict[str, Any]:
        return {"mode": self.mode, "pieces": self.pieces, "semantic": self.semantic, "reason": self.reason}


def build_index(
    store: Store,
    repository: str,
    snapshot: str,
    doc: GraphDocument,
    *,
    embedder: Any = None,
    seconds: float = EMBED_SECONDS,
    stopped: Callable[[], bool] = lambda: False,
) -> IndexReport:
    """Chunk the stored text, write the lexical index, then (with an embedder) the vectors in batches."""
    generation = store.analysis_sha256(repository, snapshot)
    if generation is None:
        raise ValueError(f"snapshot not stored: {repository} {snapshot}")
    texts = store.file_texts(repository, snapshot)
    found, stats = pieces(doc, texts)
    model = "" if embedder is None else embedder.setting
    header = SearchHeader(
        generation=generation, chunker=CHUNKER_VERSION, embed_model=model, dimensions=None, pieces=len(found),
        embedded=0, lexical=stats.lexical, semantic="not_available" if embedder is None else "embedding",
        reason="no_model" if embedder is None else None, files_indexed=stats.files_indexed,
        files_skipped=stats.files_skipped,
    )
    store.put_search_index(repository, snapshot, header, found)
    if embedder is None:
        return IndexReport(len(found), stats.files_indexed, "lexical", "not_available", "no_model", "", None)
    from graphora.search.embed import embed_pieces

    semantic, reason, embedded, dims = embed_pieces(store, repository, snapshot, found, texts, embedder, seconds, stopped)
    store.update_search_status(repository, snapshot, semantic=semantic, reason=reason, embedded=embedded,
                               dimensions=dims, embed_model=model)
    mode = "hybrid" if semantic == "available" else "lexical"
    return IndexReport(len(found), stats.files_indexed, mode, semantic, reason, model, dims)


def report_from_header(header: SearchHeader) -> IndexReport:
    mode = "hybrid" if header.semantic == "available" else "lexical"
    return IndexReport(header.pieces, header.files_indexed, mode, header.semantic, header.reason, header.embed_model,
                       header.dimensions)


def record_failure(store: Store, repository: str, snapshot: str, exc: BaseException) -> IndexReport:
    """An indexing error, recorded on the index when there is one (FR-005)."""
    reason = f"error: {type(exc).__name__}: {exc}".splitlines()[0][:200]
    header = store.get_search_index(repository, snapshot)
    if header is not None:
        store.update_search_status(repository, snapshot, semantic="not_available", reason=reason,
                                   embedded=header.embedded, dimensions=header.dimensions,
                                   embed_model=header.embed_model)
        return IndexReport(header.pieces, header.files_indexed, "lexical", "not_available", reason,
                           header.embed_model, header.dimensions)
    return IndexReport(0, 0, "lexical", "not_available", reason, "", None)


def record_model_unavailable(store: Store, repository: str, snapshot: str, reason: str) -> IndexReport:
    """The lexical index is written; the configured model could not even be set up."""
    header = store.get_search_index(repository, snapshot)
    assert header is not None
    store.update_search_status(repository, snapshot, semantic="not_available", reason=reason, embedded=0,
                               dimensions=None, embed_model="")
    return IndexReport(header.pieces, header.files_indexed, "lexical", "not_available", reason, "", None)
