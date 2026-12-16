import { TopRisks } from "./TopRisks";
import { historyLine, Treemap } from "./Treemap";
import "./insights.css";

import { useFiles, useHotspots } from "@/api/queries";
import { ErrorState } from "@/shell/ErrorState";
import { Loading } from "@/shell/Loading";
import { Term } from "@/shell/Term";
import { fileOnGraph, snapshotOf, type RouteState } from "@/state/route";
import { useGo } from "@/state/useRoute";

export function HotspotsPage({ route }: { route: RouteState }) {
  const go = useGo();
  const snapshot = snapshotOf(route);
  const hotspots = useHotspots(snapshot);
  const files = useFiles(snapshot);
  if (hotspots.error) return <ErrorState error={hotspots.error} onRetry={() => void hotspots.refetch()} />;
  if (!hotspots.data) return <Loading what="hotspots" />;
  const lines = new Map((files.data?.files ?? []).map((f) => [f.path, f.line_count]));
  const history = hotspots.data.history;
  const open = (node: string) => go(fileOnGraph(route, node));
  const available = history !== undefined && history.status !== "not_available";
  return (
    <div className="insight-page">
      <header className="insight-head">
        <div>
          <h1>Hotspots</h1>
          <p className="muted">
            Files that change often <em>and</em> that many files depend on: where a mistake is most likely and costs
            most.
          </p>
        </div>
        <span className="legend-ramp">
          low <i /> high
        </span>
      </header>
      <div className="explain" data-testid="hotspot-formula">
        <p>
          <strong>Score = commits × files that depend on it.</strong> Commits are counted in the git history of the 12
          months before the snapshot (merges are not counted); dependents come from the graph, directly or through other
          files. Both numbers are computed, not estimated by a model.
        </p>
        <p>
          <Term k="authors">Authors</Term> is how many people made those commits: 1 means one person knows the file.
        </p>
      </div>
      {history && (
        <p className={available ? "muted" : "issue"}>
          {available ? "History read: " : "Hotspots need the git history, which is not available for this snapshot: "}
          {historyLine(history)}
          {!available && " Analyze a GitHub repository or a local git folder to get hotspots; a ZIP has no history."}
        </p>
      )}
      {available && (
        <div className="hotspots-grid">
          <section className="panel">
            <div className="label">Risk map · size = lines of code · colour = score</div>
            <p className="muted small">Hover a tile for its numbers; click to open the file on the graph.</p>
            {(hotspots.data.items ?? []).length ? (
              <Treemap items={hotspots.data.items ?? []} lines={lines} onOpen={open} />
            ) : (
              <p className="muted">No hotspots.</p>
            )}
          </section>
          <section className="panel">
            <div className="label">Top risks</div>
            <TopRisks answer={hotspots.data} onOpen={open} />
          </section>
        </div>
      )}
    </div>
  );
}
