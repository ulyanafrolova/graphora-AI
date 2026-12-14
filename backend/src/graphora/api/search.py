"""Search over HTTP (specs/023-semantic-search contracts/interfaces.md § HTTP). Same answer bytes as
`graphora search --format json` and the MCP tool."""

from __future__ import annotations

import threading
from collections import OrderedDict

from fastapi import APIRouter, Request
from fastapi.responses import Response

from graphora.api.errors import bad_request
from graphora.api.routes import _INT, _params, stored_index
from graphora.mcp.served import Served
from graphora.search.embed import setting_from_env
from graphora.search.limits import DEFAULT_LIMIT, MAX_LIMIT, MAX_QUERY_CHARS
from graphora.search.results import dumps
from graphora.search.retrieve import retrieve
from graphora.store import Store

CACHED_INDEXES = 4


class _Lru(OrderedDict):
    """The loaded indexes of the most recently searched snapshots; `search.loaded.cached` checks each against the
    stored header before use, so a rebuilt index or a replaced analysis is loaded again."""

    def __getitem__(self, key):  # noqa: ANN001, ANN204
        self.move_to_end(key)
        return super().__getitem__(key)

    def get(self, key, default=None):  # noqa: ANN001, ANN201
        return self[key] if key in self else default

    def __setitem__(self, key, value):  # noqa: ANN001, ANN204
        super().__setitem__(key, value)
        self.move_to_end(key)
        while len(self) > CACHED_INDEXES:
            self.popitem(last=False)


def router(store: Store, embed_model: str | None = None) -> APIRouter:
    api = APIRouter(prefix="/api/v1")
    cache: _Lru = _Lru()
    lock = threading.Lock()
    configured = embed_model or setting_from_env()

    @api.get(
        "/search",
        openapi_extra={
            "parameters": [
                {"name": "repository", "in": "query", "required": True, "schema": {"type": "string"}},
                {"name": "snapshot", "in": "query", "required": True, "schema": {"type": "string"}},
                {"name": "q", "in": "query", "required": True,
                 "schema": {"type": "string", "minLength": 1, "maxLength": MAX_QUERY_CHARS}},
                {"name": "limit", "in": "query", "required": False,
                 "schema": {"type": "integer", "minimum": 1, "maximum": MAX_LIMIT, "default": DEFAULT_LIMIT}},
                {"name": "expand", "in": "query", "required": False, "schema": {"type": "boolean", "default": True}},
            ]
        },
    )
    def search(request: Request) -> Response:
        params = _params(request, ("repository", "snapshot", "q"), ("limit", "expand"))
        limit = DEFAULT_LIMIT
        if "limit" in params:
            if not _INT.fullmatch(params["limit"]):
                raise bad_request("limit must be an integer")
            limit = int(params["limit"])
        if params.get("expand", "true") not in ("true", "false"):
            raise bad_request("expand must be true or false")
        ix = stored_index(store, params["repository"], params["snapshot"])
        served = Served(ix, params["repository"], store, cache)
        with lock:
            try:
                answer = retrieve(served, params["q"], limit, params.get("expand", "true") == "true",
                                  configured_model=configured)
            except ValueError as exc:
                raise bad_request(str(exc)) from None
        return Response(dumps(answer), media_type="application/json")

    return api
