"""Graph neighbours of the first hits (specs/023-semantic-search research R8). Filled in by US2."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from graphora.mcp.served import Served
    from graphora.search.results import Hit


def expand_hits(served: Served, hits: list[Hit]) -> list[Hit]:
    return hits
