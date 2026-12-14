"""The analyze-and-store flow shared by `graphora analyze --store` and the job runner
(specs/010-end-to-end-pipeline research § R2, contracts/pipeline-api.md)."""

from __future__ import annotations

import dataclasses
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from graphora.graph.build import analyze
from graphora.history import history_final, with_history
from graphora.ingest import github
from graphora.ingest.fetch import IngestLimits, fetch_snapshot, with_skipped
from graphora.ingest.source import GitHubSource, Source, ZipSource
from graphora.ingest.walk import Deadline
from graphora.search.limits import EMBED_SECONDS

if TYPE_CHECKING:  # psycopg is imported only when a store is used
    from graphora.graph.model import GraphDocument
    from graphora.search.index import IndexReport
    from graphora.store import Store, StoredAnalysis

Stage = Literal["resolving", "fetching", "analyzing", "storing", "indexing"]
Action = Literal["stored", "replaced", "reused"]

LIMIT_KEYS = ("max_files", "max_bytes", "max_seconds", "max_archive_bytes", "max_extract_bytes", "max_entries")


@dataclass(frozen=True)
class PipelineLimits:
    """The six ingest and analysis limits; defaults equal the `graphora analyze` defaults."""

    max_files: int = 5000
    max_bytes: int = 50 * 1024 * 1024
    max_seconds: float = 300
    max_archive_bytes: int = IngestLimits.max_archive_bytes
    max_extract_bytes: int = IngestLimits.max_extract_bytes
    max_entries: int = IngestLimits.max_entries

    def ingest(self) -> IngestLimits:
        return IngestLimits(self.max_archive_bytes, self.max_extract_bytes, self.max_entries)

    def as_dict(self) -> dict[str, float]:
        return {key: getattr(self, key) for key in LIMIT_KEYS}


@dataclass(frozen=True)
class PipelineResult:
    analysis: StoredAnalysis
    action: Action
    fetched: str | None  # the CLI's "fetched … at …" / "extracted …" info; None for a local folder or a reuse
    index: IndexReport | None = None  # 023: the search index built after storing; None when skipped


def _no_stage(stage: Stage) -> None:
    pass


def run_pipeline(
    source: Source,
    limits: PipelineLimits,
    store: Store,
    deadline: Deadline,
    on_stage: Callable[[Stage], None] = _no_stage,
    workdir: Path | None = None,
    history: bool = True,
    index: bool = True,
    index_seconds: float = EMBED_SECONDS,
    stopped: Callable[[], bool] = lambda: False,
    embed_model: str | None = None,
) -> PipelineResult:
    """Resolve (GitHub), reuse or fetch, analyze and store. Raises the ingest, limit and store errors as is."""
    sha = None
    if isinstance(source, GitHubSource):
        on_stage("resolving")
        sha = github.resolve_sha(source, deadline)
        stored = store.find_reusable(f"github.com/{source.owner}/{source.repo}", sha)
        if stored is not None and (not history or history_final(stored.graph)):  # nothing to download (005 FR-008)
            report = _search_index(store, stored, None, "reused", index, on_stage, index_seconds, stopped, embed_model)
            return PipelineResult(stored, "reused", None, report)
    on_stage("fetching")
    with fetch_snapshot(source, limits.ingest(), deadline, sha=sha, workdir=workdir) as fetched:
        on_stage("analyzing")
        result = analyze(fetched.root, limits.max_files, limits.max_bytes, deadline, snapshot=fetched.snapshot)
        doc = with_history(with_skipped(result.doc, fetched.skipped), fetched, deadline, history, limits.max_archive_bytes)
        result = dataclasses.replace(result, doc=doc)
        on_stage("storing")
        stored_result = store.put(fetched.repository, result)
    report = _search_index(
        store, stored_result.analysis, result.doc, stored_result.action, index, on_stage, index_seconds, stopped,
        embed_model,
    )
    info = None
    if isinstance(source, GitHubSource):
        info = f"fetched {fetched.repository} at {fetched.snapshot}"
    elif isinstance(source, ZipSource):
        info = f"extracted {source.path.name}"
    return PipelineResult(stored_result.analysis, stored_result.action, info, report)


def _search_index(
    store: Store,
    saved: StoredAnalysis,
    doc: GraphDocument | None,
    action: Action,
    index: bool,
    on_stage: Callable[[Stage], None],
    seconds: float,
    stopped: Callable[[], bool],
    embed_model: str | None,
) -> IndexReport | None:
    """A new or replaced analysis is indexed; a reused one only when its index is missing or stale (023 R9)."""
    if not index:
        return None
    from graphora.search.index import report_from_header
    from graphora.search.loaded import is_stale

    header = store.get_search_index(saved.repository, saved.snapshot)
    if action == "reused" and header is not None and not is_stale(header, embed_model):
        return report_from_header(header)
    on_stage("indexing")
    if doc is None:
        from graphora.graph.load import loads

        doc = loads(saved.graph)
    return index_snapshot(store, saved.repository, saved.snapshot, doc, seconds, stopped, embed_model)


def index_snapshot(
    store: Store,
    repository: str,
    snapshot: str,
    doc: GraphDocument,
    seconds: float,
    stopped: Callable[[], bool],
    embed_model: str | None = None,
) -> IndexReport:
    """Build the search index of a stored snapshot (023 research R9). It has its own deadline, not the analysis
    deadline: the analysis is already stored. A long semantic indexing keeps a job worker busy until it ends;
    jobs can skip it, and `serve` can run more workers. Every failure is recorded on the index, never raised."""
    from graphora.search.embed import EmbedUnavailable, embedder_from_setting
    from graphora.search.index import build_index, record_failure, record_model_unavailable

    try:
        try:
            embedder = None if not embed_model else embedder_from_setting(embed_model)
        except EmbedUnavailable as exc:
            build_index(store, repository, snapshot, doc, seconds=seconds, stopped=stopped)
            return record_model_unavailable(store, repository, snapshot, exc.message)
        return build_index(store, repository, snapshot, doc, embedder=embedder, seconds=seconds, stopped=stopped)
    except Exception as exc:  # noqa: BLE001 — indexing never fails the analysis (FR-005)
        return record_failure(store, repository, snapshot, exc)
