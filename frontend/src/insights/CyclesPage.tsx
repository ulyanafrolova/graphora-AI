import { Link } from "react-router";

import { CutCard } from "./CutCard";
import { CycleList } from "./CycleList";
import "./insights.css";

import { useCycles, useLineTexts } from "@/api/queries";
import { nodeName } from "@/graph/names";
import { ErrorState } from "@/shell/ErrorState";
import { Loading } from "@/shell/Loading";
import { Term } from "@/shell/Term";
import { DEFAULT, fileOnGraph, snapshotOf, toPath, type RouteState } from "@/state/route";
import { useAsk, useGo } from "@/state/useRoute";

export function CyclesPage({ route }: { route: RouteState }) {
  const go = useGo();
  const askAbout = useAsk();
  const snapshot = snapshotOf(route);
  const cycles = useCycles(snapshot);
  const groups = cycles.data?.groups ?? [];
  const index = route.group !== null && route.group <= groups.length ? route.group - 1 : groups.length ? 0 : null;
  const group = index === null ? null : groups[index];
  const wanted = (group?.suggested_cut?.links ?? []).flatMap((l) =>
    l.edges[0] ? [{ path: nodeName(l.edges[0].source), line: l.edges[0].line }] : [],
  );
  const lines = useLineTexts(snapshot, wanted);
  const isCut = (l: { source: string; target: string }) =>
    group?.suggested_cut?.links.some((c) => c.source === l.source && c.target === l.target) ?? false;

  if (cycles.error) return <ErrorState error={cycles.error} onRetry={() => void cycles.refetch()} />;
  if (!cycles.data) return <Loading what="cycles" />;
  const modules = new Set(groups.flatMap((g) => g.files)).size;
  return (
    <div className="insight-page">
      <header className="insight-head">
        <div>
          <h1>Cycles</h1>
          <p className="muted">
            Files that import each other in a loop, found with graph algorithms. Every link of a cycle is an import
            line you can open.
          </p>
        </div>
        <span className={cycles.data.total > 0 ? "pill cycle" : "pill resolved"}>
          {cycles.data.total} cycles · {modules} modules
        </span>
      </header>
      <div className="explain">
        <p>
          <strong>Why it matters.</strong> Files in a <Term k="cycle">cycle</Term> cannot be understood, tested or
          moved one at a time, and in Python or JavaScript a cycle can fail when the modules load. A cycle marked{" "}
          <span className="pill">type-only</span> loops only through type imports and does not fail at run time.
        </p>
        <p>
          <strong>Edge to remove</strong> is a set of imports whose removal breaks the loop: the smallest one for
          groups of up to 20 files, a greedy choice for larger groups (the card says which). It is a suggestion
          computed from the graph, not a judgement about your design.
        </p>
      </div>
      {groups.length === 0 && (
        <p className="explain" data-testid="no-cycles">
          <strong>No cycles in this snapshot.</strong> No group of analyzed files imports each other in a loop.
        </p>
      )}
      <div className="cycles-grid">
        <CycleList groups={groups} selected={index} onSelect={(i) => go({ ...route, group: i + 1 })} />
        {group && (
          <section className="panel">
            <div className="label">The loop · {group.cycle.length} imports</div>
            <ul className="rows">
              {group.cycle.map((l) => {
                const e = l.edges[0];
                return (
                  <li key={`${l.source}->${l.target}`} className={isCut(l) ? "cut" : ""}>
                    <span className="mono">{`${nodeName(l.source)} → ${nodeName(l.target)}`}</span>
                    {e && (
                      <Link
                        className="mono"
                        title="Open the import line"
                        to={toPath({ ...DEFAULT, ...snapshot, screen: "code", path: nodeName(e.source), line: e.line })}
                      >
                        {`${nodeName(e.source)}:${e.line}`}
                      </Link>
                    )}
                    {l.confidence === "heuristic" && <span className="pill heuristic">likely</span>}
                  </li>
                );
              })}
            </ul>
            <p>
              <Link to={toPath(group.files[0] === undefined ? { ...DEFAULT, ...snapshot } : fileOnGraph(snapshot, group.files[0]))}>
                Show on the graph
              </Link>
            </p>
            <div className="label">After the suggested removal</div>
            <ul className="rows">
              {group.cycle
                .filter((l) => !isCut(l))
                .map((l) => (
                  <li key={`${l.source}->${l.target}`}>
                    <span className="mono">{`${nodeName(l.source)} → ${nodeName(l.target)}`}</span>
                  </li>
                ))}
            </ul>
          </section>
        )}
        {group && <CutCard group={group} lines={lines} onAsk={(question) => askAbout(route, question)} />}
      </div>
    </div>
  );
}
