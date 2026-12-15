"""Graph neighbours of the first hits (specs/023-semantic-search research R8). Facts of the graph with their
provenance, taken only from `graph.queries.neighbors`; files only, externals are left out."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from graphora.graph import queries
from graphora.search.limits import EXPAND_HITS, EXPAND_NEIGHBORS
from graphora.search.results import Hit, Neighbor

if TYPE_CHECKING:
    from graphora.graph.results import Item
    from graphora.mcp.served import Served


def _neighbor(item: Item, snapshot: str, ranks: dict[str, int]) -> Neighbor:
    from graphora.tools.agent import _best, _claim

    link = item.chain[0]
    edge = _best(link.edges)
    path = item.node.removeprefix("file:")
    return Neighbor(path, edge.line, link.confidence, _claim(snapshot, item.chain), ranks.get(path))


def _pick(items: tuple[Item, ...] | None, snapshot: str, ranks: dict[str, int]) -> tuple[Neighbor, ...]:
    files = [i for i in items or () if i.node.startswith("file:")]
    return tuple(_neighbor(i, snapshot, ranks) for i in files[:EXPAND_NEIGHBORS])


def expand_hits(served: Served, hits: list[Hit]) -> list[Hit]:
    """The first EXPAND_HITS hits in analyzed files get up to EXPAND_NEIGHBORS importers and imports each."""
    ix = served.index
    ranks: dict[str, int] = {}
    for hit in hits:
        ranks.setdefault(hit.path, hit.rank)
    out, expanded = [], 0
    for hit in hits:
        node = f"file:{hit.path}"
        if expanded >= EXPAND_HITS or hit.kind == "section" or node not in ix.nodes:
            out.append(hit)
            continue
        expanded += 1
        answer = queries.neighbors(ix, node, include_type_only=True, limit=None)
        others = {p: r for p, r in ranks.items() if p != hit.path}
        incoming = _pick(answer.incoming, served.snapshot, others)
        outgoing = _pick(answer.outgoing, served.snapshot, others)
        out.append(replace(hit, incoming=incoming, outgoing=outgoing))
    return out
