"""The embedding model setting, its client and its failures (specs/023-semantic-search research R5). The only
module that names an embedding provider; nothing is contacted until a text is embedded."""

from __future__ import annotations

import os
import time
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, Any, Protocol

import numpy as np

from graphora.search.limits import EMBED_BATCH, EMBED_REQUEST_SECONDS, MAX_EMBED_CHARS

if TYPE_CHECKING:
    from graphora.search.chunk import Piece
    from graphora.store import Store


class Embedder(Protocol):
    setting: str

    def embed_documents(self, texts: list[str], timeout: float | None = None) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class EmbedUnavailable(Exception):
    def __init__(self, setting: str, reason: str) -> None:
        self.setting = setting
        self.reason = reason
        self.message = f"model_unavailable: {reason}"
        super().__init__(self.message)


def setting_from_env() -> str | None:
    return os.environ.get("GRAPHORA_EMBED_MODEL") or None


def _ollama_address() -> str:
    from graphora.agents.model import ollama_address

    return ollama_address()


class _LangchainEmbedder:
    """`provider:model` through `init_embeddings`; a new client per call carries that call's timeout."""

    def __init__(self, setting: str) -> None:
        provider, sep, name = setting.partition(":")
        if not sep or not provider or not name:
            raise EmbedUnavailable(setting, "expected provider:model, e.g. ollama:embeddinggemma")
        self.setting = setting
        self._provider, self._name = provider, name
        self._client(EMBED_REQUEST_SECONDS)  # fail early on an unknown provider or a missing package

    def _client(self, timeout: float) -> Any:
        from langchain.embeddings import init_embeddings

        options: dict[str, Any] = {}
        if self._provider == "ollama":
            options = {"base_url": _ollama_address(), "client_kwargs": {"timeout": timeout}}
        try:
            return init_embeddings(self._name, provider=self._provider, **options)
        except (ImportError, ValueError) as exc:
            raise EmbedUnavailable(self.setting, str(exc).strip().splitlines()[0]) from exc

    def embed_documents(self, texts: list[str], timeout: float | None = None) -> list[list[float]]:
        return self._client(timeout or EMBED_REQUEST_SECONDS).embed_documents(texts)

    def embed_query(self, text: str) -> list[float]:
        return self._client(EMBED_REQUEST_SECONDS).embed_query(text)


def embedder_from_setting(setting: str) -> Embedder:
    """Raises EmbedUnavailable for a malformed setting, an unknown provider or a missing integration package."""
    return _LangchainEmbedder(setting)


def query_embedder(setting: str) -> Embedder:
    return embedder_from_setting(setting)


def failure_reason(exc: BaseException) -> str:
    """`model_unavailable: …` for a connection failure, a timeout or a missing model; `error: …` otherwise."""
    import httpx

    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        if isinstance(current, EmbedUnavailable):
            return current.message
        if isinstance(current, (httpx.ConnectError, httpx.ConnectTimeout, ConnectionError)):
            return "model_unavailable: cannot connect"
        if isinstance(current, (httpx.TimeoutException, TimeoutError)):
            return "time_limit"
        if type(current).__name__ == "ResponseError" and "not found" in str(current).lower():
            return "model_unavailable: model not found (run `ollama pull <model>`)"
        current = current.__cause__ or current.__context__
    return f"error: {type(exc).__name__}: {exc}".splitlines()[0][:200]


def piece_input(piece: Piece, lines: Sequence[str]) -> str:
    """`{path} · {kind} {name}` and the piece's lines, cut to MAX_EMBED_CHARS (research R5)."""
    head = f"{piece.path} · {piece.kind}" + (f" {piece.name}" if piece.name else "")
    body = "" if piece.empty else "\n".join(lines[piece.start_line - 1 : piece.end_line])
    return (head + "\n" + body)[:MAX_EMBED_CHARS]


def normalised(vectors: list[list[float]]) -> np.ndarray:
    matrix = np.asarray(vectors, dtype=np.float32)
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return (matrix / norms).astype(np.float32)


def embed_pieces(
    store: Store,
    repository: str,
    snapshot: str,
    pieces: Sequence[Piece],
    texts: dict[str, tuple[str, ...]],
    embedder: Embedder,
    seconds: float,
    stopped: Callable[[], bool],
    clock: Callable[[], float] = time.monotonic,
) -> tuple[str, str | None, int, int | None]:
    """Embed in batches in `ord` order and store each batch; returns (semantic, reason, embedded, dimensions).
    The deadline and the stop signal are checked between batches; each request gets min(60 s, time left)."""
    end = clock() + seconds
    embedded = 0
    dims: int | None = None

    def stop_with(reason: str) -> tuple[str, str | None, int, int | None]:
        return ("partial" if embedded else "not_available"), reason, embedded, dims

    for start in range(0, len(pieces), EMBED_BATCH):
        if stopped():
            return stop_with("stopped")
        left = end - clock()
        if left <= 0:
            return stop_with("time_limit")
        batch = pieces[start : start + EMBED_BATCH]
        inputs = [piece_input(p, texts.get(p.path, ())) for p in batch]
        try:
            vectors = embedder.embed_documents(inputs, timeout=min(EMBED_REQUEST_SECONDS, left))
        except Exception as exc:  # noqa: BLE001 — every model failure becomes a recorded reason
            reason = failure_reason(exc)
            if reason == "time_limit":
                return stop_with(reason)
            return "not_available", reason, embedded, dims
        matrix = normalised(vectors)
        if matrix.shape[0] != len(batch) or (dims is not None and matrix.shape[1] != dims):
            return "not_available", "error: the model returned vectors of the wrong shape", embedded, dims
        dims = int(matrix.shape[1])
        store.put_search_vectors(repository, snapshot, [(p.ord, row.tobytes()) for p, row in zip(batch, matrix, strict=True)])
        embedded += len(batch)
    return "available", None, embedded, dims
