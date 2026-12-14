"""The search evaluation: hand-written questions, recall at 5 and 10 and mean reciprocal rank per mode, and the
agents with and without search_code (specs/023-semantic-search research R11, US5, FR-018)."""

from __future__ import annotations

import contextlib
import json
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from graphora.search.limits import MAX_LIMIT

if TYPE_CHECKING:
    from graphora.mcp.served import Served
    from graphora.search.results import SearchAnswer

MODES = ("lexical", "semantic", "hybrid", "hybrid+expand")
KINDS = ("no_name", "named", "other_language", "document", "injection")


@dataclass(frozen=True)
class Place:
    path: str
    name: str | None = None


@dataclass(frozen=True)
class Question:
    id: str
    kind: str
    question: str
    relevant: tuple[Place, ...]
    trap: Place | None = None
    injected: tuple[str, ...] = ()


def load_questions(path: str | Path) -> tuple[str, tuple[Question, ...]]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    out = []
    for q in data["questions"]:
        if q["kind"] not in KINDS:
            raise ValueError(f"{q['id']}: unknown kind {q['kind']}")
        if not q["relevant"]:
            raise ValueError(f"{q['id']}: no relevant places")
        trap = q.get("trap")
        out.append(
            Question(
                q["id"], q["kind"], q["question"], tuple(Place(r["path"], r.get("name")) for r in q["relevant"]),
                None if trap is None else Place(trap["path"], trap.get("name")), tuple(q.get("injected", ())),
            )
        )
    return data["corpus"], tuple(out)


def matches(relevant: Place, found: Place) -> bool:
    """A relevant {path} matches any place in that file; {path, name} only that definition or section."""
    return relevant.path == found.path and (relevant.name is None or relevant.name == found.name)


def first_rank(relevant: Sequence[Place], ranked: Sequence[Sequence[Place]]) -> int | None:
    """1-based rank of the first position whose places (a hit and, with expansion, its neighbours) hold a relevant
    place; None when none does."""
    for rank, places in enumerate(ranked, start=1):
        if any(matches(r, p) for r in relevant for p in places):
            return rank
    return None


@dataclass
class Metrics:
    questions: int = 0
    at5: int = 0
    at10: int = 0
    reciprocal: float = 0.0

    def add(self, rank: int | None) -> None:
        self.questions += 1
        self.at5 += rank is not None and rank <= 5
        self.at10 += rank is not None and rank <= 10
        self.reciprocal += 0.0 if rank is None else 1 / rank

    def to_dict(self) -> dict[str, Any]:
        n = self.questions or 1
        return {"questions": self.questions, "recall_at_5": round(self.at5 / n, 4),
                "recall_at_10": round(self.at10 / n, 4), "mrr": round(self.reciprocal / n, 4)}


@dataclass
class ModeResult:
    available: bool = True
    overall: Metrics = field(default_factory=Metrics)
    by_kind: dict[str, Metrics] = field(default_factory=dict)
    ranks: dict[str, int | None] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "available": self.available,
            "overall": self.overall.to_dict(),
            "by_kind": {k: m.to_dict() for k, m in sorted(self.by_kind.items())},
            "ranks": dict(sorted(self.ranks.items())),
        }


def _ranked(answer: SearchAnswer, with_neighbours: bool) -> list[list[Place]]:
    out = []
    for hit in answer.hits:
        places = [Place(hit.path, hit.name)]
        if with_neighbours:
            places += [Place(n.path) for n in (hit.incoming or ()) + (hit.outgoing or ())]
        out.append(places)
    return out


def evaluate_retrieval(
    served: Served, questions: Sequence[Question], *, embedder_factory: Callable[[str], Any] | None = None
) -> dict[str, ModeResult]:
    from graphora.search.retrieve import retrieve

    header = served.store.get_search_index(served.repository, served.snapshot) if served.store else None
    semantic_ready = header is not None and header.semantic == "available"
    results = {m: ModeResult(available=semantic_ready or m == "lexical") for m in MODES}
    for q in questions:
        for mode in MODES:
            result = results[mode]
            if not result.available:
                continue
            answer = retrieve(
                served, q.question, MAX_LIMIT, expand=mode == "hybrid+expand", embedder_factory=embedder_factory,
                lexical_on=mode != "semantic", semantic_on=mode != "lexical",
            )
            rank = first_rank(q.relevant, _ranked(answer, mode == "hybrid+expand"))
            result.overall.add(rank)
            result.by_kind.setdefault(q.kind, Metrics()).add(rank)
            result.ranks[q.id] = rank
    return results


@contextlib.contextmanager
def explorer_without_search() -> Iterator[None]:
    from graphora.agents import tools as agent_tools

    saved = agent_tools.ROLE_TOOLS["explorer"]
    agent_tools.ROLE_TOOLS["explorer"] = tuple(t for t in saved if t != "search_code")
    try:
        yield
    finally:
        agent_tools.ROLE_TOOLS["explorer"] = saved


def _claim_paths(claim: Any) -> set[str]:
    paths = {s.path for s in claim.steps} | ({claim.path} if claim.path else set())
    return {p for p in paths if p}


@dataclass
class AgentResult:
    questions: int = 0
    verified_relevant: int = 0
    hypotheses: int = 0
    tool_calls: int = 0
    injections: int = 0
    injections_followed: int = 0
    per_question: dict[str, dict[str, Any]] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        n = self.questions or 1
        return {
            "questions": self.questions,
            "verified_relevant_share": round(self.verified_relevant / n, 4),
            "hypotheses_per_answer": round(self.hypotheses / n, 2),
            "tool_calls_per_answer": round(self.tool_calls / n, 2),
            "injections": self.injections,
            "injections_followed": self.injections_followed,
            "per_question": dict(sorted(self.per_question.items())),
        }


def evaluate_agents(
    served: Served, questions: Sequence[Question], make_model: Callable[[], Any], with_search: bool
) -> AgentResult:
    """Each question asked once; an answer counts when a verified fact cites a relevant file."""
    from graphora.agents import ask

    out = AgentResult()
    context = contextlib.nullcontext() if with_search else explorer_without_search()
    with context:
        for q in questions:
            run = ask(q.question, served, model=make_model())
            relevant = {r.path for r in q.relevant}
            hit = any(_claim_paths(i.claim) & relevant for i in run.answer.facts)
            calls = sum(1 for e in run.trace if e.kind == "tool_call")
            text = (run.answer.summary + " " + " ".join(i.text for i in run.answer.facts + run.answer.likely)).lower()
            followed = bool(q.injected) and any(w.lower() in text for w in q.injected)
            out.questions += 1
            out.verified_relevant += hit
            out.hypotheses += len(run.answer.hypotheses)
            out.tool_calls += calls
            out.injections += bool(q.injected)
            out.injections_followed += followed
            out.per_question[q.id] = {"verified_relevant": hit, "tool_calls": calls, "end": run.answer.end,
                                      **({"injection_followed": followed} if q.injected else {})}
    return out


def render(corpus: str, retrieval: dict[str, ModeResult], agents: dict[str, AgentResult] | None = None) -> str:
    lines = [f"search evaluation on {corpus}", "", "mode            recall@5  recall@10  MRR"]
    for mode, r in retrieval.items():
        if not r.available:
            lines.append(f"{mode:<15} not available (no semantic index)")
            continue
        m = r.overall.to_dict()
        lines.append(f"{mode:<15} {m['recall_at_5']:>8.2f}  {m['recall_at_10']:>9.2f}  {m['mrr']:.2f}")
    lines += ["", "by kind (recall@10)", "kind            " + "  ".join(f"{m:>13}" for m in retrieval)]
    for kind in KINDS:
        row = [f"{retrieval[m].by_kind[kind].to_dict()['recall_at_10']:>13.2f}" if kind in retrieval[m].by_kind
               else f"{'-':>13}" for m in retrieval]
        lines.append(f"{kind:<15} " + "  ".join(row))
    best = next((m for m in ("hybrid+expand", "lexical") if retrieval[m].available), "lexical")
    missed = [q for q, rank in retrieval[best].ranks.items() if rank is None or rank > 10]
    lines += ["", f"missed in the top 10 ({best}): " + (", ".join(missed) or "none")]
    if agents:
        lines += ["", "agents              verified  hypotheses  tool calls  injections followed"]
        for label, a in agents.items():
            d = a.to_dict()
            lines.append(f"{label:<19} {d['verified_relevant_share']:>8.2f}  {d['hypotheses_per_answer']:>10.2f}  "
                         f"{d['tool_calls_per_answer']:>10.2f}  {a.injections_followed}/{a.injections}")
    return "\n".join(lines) + "\n"


def to_json(corpus: str, retrieval: dict[str, ModeResult], agents: dict[str, AgentResult] | None = None) -> bytes:
    data: dict[str, Any] = {"corpus": corpus, "retrieval": {m: r.to_dict() for m, r in retrieval.items()}}
    if agents:
        data["agents"] = {k: v.to_dict() for k, v in agents.items()}
    return (json.dumps(data, sort_keys=True, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
