"""Score the raw runs against the ground truth. Everything is computed by code: no judge model, no manual marks.

For a question whose answer is a set of files:
  recall     = expected files that the answer names / expected files      (completeness)
  precision  = named files that are expected / named files                (correctness)
  f1         = harmonic mean; exact = the two sets are equal
  unsupported = named files that are not expected: `wrong` (the file exists) + `invented` (no such file)
For a yes/no question: correct or not. A run without an ANSWER line scores 0 and counts as `no_answer`.

usage: python score.py [results/raw.jsonl] -> results/scores.json, results/summary.md
"""

from __future__ import annotations

import json
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent


def parse(answer: str, kind: str) -> list[str] | str | None:
    lines = [ln for ln in answer.splitlines() if ln.strip().upper().startswith("ANSWER:")]
    if not lines:
        return None
    body = lines[-1].split(":", 1)[1].strip()
    if kind == "yesno":
        words = re.findall(r"[a-z]+", body.lower())
        return words[0] if words and words[0] in ("yes", "no") else None
    try:
        value = json.loads(body)
    except ValueError:
        value = re.findall(r"[\w./-]+\.py", body)
    if not isinstance(value, list):
        return None
    return sorted({str(v).strip().removeprefix("./").removeprefix("file:") for v in value})


def score(row: dict, question: dict, files: set[str]) -> dict:
    out = {k: row[k] for k in ("group", "id", "trial", "seconds", "tokens_in", "tokens_out", "model_calls", "error")}
    out["tool_calls"] = len(row["tool_calls"])
    out["files_read"] = len({t["args"].get("path") for t in row["tool_calls"] if t["tool"] in ("read_file", "read_lines")})
    out["kind"] = question["kind"]
    given = parse(row["answer"], question["answer"])
    out["no_answer"] = given is None
    expected = question["expected"]
    if question["answer"] == "yesno":
        out |= {"correct": given == expected, "f1": 1.0 if given == expected else 0.0, "unsupported": 0}
        return out
    if given is None:  # no ANSWER line: nothing is credited, even when the expected set is empty
        return out | {"precision": 0.0, "recall": 0.0, "f1": 0.0, "correct": False, "expected": len(expected), "named": 0, "wrong": 0, "invented": 0, "unsupported": 0}
    named, want = set(given), set(expected)
    hit = named & want
    precision = len(hit) / len(named) if named else (1.0 if not want else 0.0)
    recall = len(hit) / len(want) if want else (1.0 if not named else 0.0)
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    invented = sorted(named - files)
    wrong = sorted((named - want) & files)
    out |= {
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "f1": round(f1, 3),
        "correct": named == want,
        "expected": len(want),
        "named": len(named),
        "wrong": len(wrong),
        "invented": len(invented),
        "unsupported": len(wrong) + len(invented),
    }
    return out


def mean(values: list[float]) -> float:
    return round(statistics.fmean(values), 3) if values else 0.0


def aggregate(rows: list[dict]) -> dict:
    return {
        "runs": len(rows),
        "exact": sum(1 for r in rows if r["correct"]),
        "f1": mean([r["f1"] for r in rows]),
        "precision": mean([r["precision"] for r in rows if "precision" in r]),
        "recall": mean([r["recall"] for r in rows if "recall" in r]),
        "unsupported": sum(r["unsupported"] for r in rows),
        "invented": sum(r.get("invented", 0) for r in rows),
        "no_answer": sum(1 for r in rows if r["no_answer"]),
        "tool_calls": mean([r["tool_calls"] for r in rows]),
        "seconds": mean([r["seconds"] for r in rows]),
        "tokens_in": mean([r["tokens_in"] for r in rows]),
        "tokens_out": mean([r["tokens_out"] for r in rows]),
    }


def main() -> int:
    raw = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "results" / "raw.jsonl"
    spec = json.loads((HERE / "questions.json").read_text())
    questions = {q["id"]: q for q in spec["questions"]}
    root = HERE / "work" / "repo" / spec["root"]
    files = {p.relative_to(root).as_posix() for p in root.rglob("*.py")}
    rows = [score(json.loads(line), questions[json.loads(line)["id"]], files) for line in raw.read_text().splitlines() if line.strip()]

    groups = sorted({r["group"] for r in rows})
    by_group = {g: aggregate([r for r in rows if r["group"] == g]) for g in groups}
    kinds = sorted({r["kind"] for r in rows})
    by_kind = {k: {g: aggregate([r for r in rows if r["group"] == g and r["kind"] == k]) for g in groups} for k in kinds}
    spread: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for r in rows:
        spread[r["id"]][r["group"]].append(r["f1"])
    repeated = {q: {g: v for g, v in gs.items()} for q, gs in sorted(spread.items()) if any(len(v) > 1 for v in gs.values())}
    out = {"commit": spec["commit"], "by_group": by_group, "by_kind": by_kind, "repeated_f1": repeated, "runs": rows}
    (raw.parent / "scores.json").write_text(json.dumps(out, indent=2) + "\n")

    cols = ("runs", "exact", "f1", "precision", "recall", "unsupported", "invented", "no_answer", "tool_calls", "seconds", "tokens_in", "tokens_out")
    md = ["| group | " + " | ".join(cols) + " |", "|---|" + "---:|" * len(cols)]
    md += [f"| {g} | " + " | ".join(str(by_group[g][c]) for c in cols) + " |" for g in groups]
    md += ["", "| kind | " + " | ".join(f"{g} exact | {g} F1" for g in groups) + " |", "|---|" + "---:|---:|" * len(groups)]
    for k in kinds:
        md.append(f"| {k} | " + " | ".join(f"{by_kind[k][g]['exact']}/{by_kind[k][g]['runs']} | {by_kind[k][g]['f1']}" for g in groups) + " |")
    md += ["", "| question | kind | " + " | ".join(f"{g} F1 | {g} s | {g} calls" for g in groups) + " |", "|---|---|" + "---:|---:|---:|" * len(groups)]
    for qid in sorted(questions):
        cells = []
        for g in groups:
            rs = [r for r in rows if r["id"] == qid and r["group"] == g]
            cells.append(f"{mean([r['f1'] for r in rs])} | {mean([r['seconds'] for r in rs])} | {mean([r['tool_calls'] for r in rs])}" if rs else "– | – | –")
        md.append(f"| {qid} | {questions[qid]['kind']} | " + " | ".join(cells) + " |")
    (raw.parent / "summary.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
