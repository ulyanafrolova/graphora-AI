import { useComponents, useCycles, useOverview, type Snapshot } from "@/api/queries";
import { shortSnapshot } from "@/shell/Header";
import { Term } from "@/shell/Term";
import { thousands } from "@/shell/format";

export function OverviewPanel({ snapshot }: { snapshot: Snapshot }) {
  const overview = useOverview(snapshot);
  const components = useComponents(snapshot);
  const cycles = useCycles(snapshot);
  return (
    <aside className="side-panel" data-testid="overview-panel">
      <div className="label">Repository</div>
      <h2 className="mono">
        {snapshot.repository} @ {shortSnapshot(snapshot.snapshot)}
      </h2>
      <div className="stats two">
        <div className="stat" data-testid="stat-files">
          <span className="muted">Files</span>
          <strong>{thousands(overview.data?.files.analyzed)}</strong>
        </div>
        <div className="stat" data-testid="stat-edges">
          <span className="muted">Edges</span>
          <strong>{thousands(overview.data?.edges)}</strong>
        </div>
        <div className="stat" data-testid="stat-components">
          <span className="muted">Components</span>
          <strong>{thousands(components.data?.total)}</strong>
        </div>
        <div className="stat" data-testid="stat-cycles">
          <span className="muted">Cycles</span>
          <strong className={cycles.data?.total ? "cycle-text" : ""}>{thousands(cycles.data?.total)}</strong>
        </div>
      </div>
      {overview.data && overview.data.unresolved_imports > 0 && (
        <p className="muted small" data-testid="unresolved-note">
          {thousands(overview.data.unresolved_imports)} imports are <Term k="unresolved">unresolved</Term>: counted, never
          guessed.
        </p>
      )}
      <div className="label">Start here</div>
      <ul className="plain">
        <li>Click a circle to open a component, then a file</li>
        <li>Select a file and switch on Impact mode to see what a change can break</li>
        <li>Search finds files and names of classes and functions</li>
      </ul>
      <div className="label">How it stays readable</div>
      <ul className="plain">
        <li>Components follow the folders</li>
        <li>Links between components are bundled</li>
        <li>Labels appear as you zoom in</li>
        <li>Collapse / expand any component</li>
      </ul>
      <div className="label">Legend</div>
      <ul className="plain">
        <li>circle size = number of files</li>
        <li>
          <span className="hot-dot" /> hotspot (churn × centrality)
        </li>
        <li>
          <span className="cycle-text">—</span> link with a cycle
        </li>
        <li>solid line = resolved (written in code)</li>
        <li>dashed line = heuristic (likely)</li>
      </ul>
    </aside>
  );
}
