import { useMemo } from "react";
import { useLocation, useNavigate } from "react-router";

import { GraphView } from "./GraphView";
import { Search } from "./Search";
import { SidePanel } from "./SidePanel";
import "./graph.css";

import { useComponents, useCycles, useGraph, useHotspots, useImpact } from "@/api/queries";
import { ErrorState } from "@/shell/ErrorState";
import { Loading } from "@/shell/Loading";
import { showSelected, snapshotOf, type RouteState } from "@/state/route";
import { useGo } from "@/state/useRoute";

export function GraphPage({ route: asked }: { route: RouteState }) {
  const go = useGo();
  const navigate = useNavigate();
  // every step on the graph is an entry of the browser history; the first entry of this tab has no step before it
  const first = useLocation().key === "default";
  const snapshot = snapshotOf(asked);
  const graph = useGraph(snapshot);
  const components = useComponents(snapshot);
  const cycles = useCycles(snapshot);
  const hotspots = useHotspots(snapshot);
  const hot = useMemo(() => new Set((hotspots.data?.items ?? []).slice(0, 10).map((i) => i.node)), [hotspots.data]);
  // fetched on selection, so that switching impact mode on does not wait for the service
  const impact = useImpact(snapshot, asked.impact || asked.node?.startsWith("file:") ? asked.node : null);
  const impacted = useMemo(
    () => (asked.impact && impact.data ? new Set((impact.data.items ?? []).map((i) => i.node)) : null),
    [asked.impact, impact.data],
  );
  // a selected file is always drawn: its component opens for it (a link from another screen, or from the side panel)
  const route = useMemo(() => showSelected(asked, components.data?.components ?? []), [asked, components.data]);
  const select = (next: Partial<RouteState>) => {
    const file = typeof next.node === "string" && next.node.startsWith("file:") && next.screen === undefined;
    go({ ...route, ...next, ...(file && route.level === "system" ? { level: "component" as const } : {}) });
  };

  const failed = graph.error ?? components.error;
  const retry = () => {
    void graph.refetch();
    void components.refetch();
  };
  if (failed) return <ErrorState error={failed} onRetry={retry} />;
  if (!graph.data || !components.data) return <Loading what="graph" />;

  return (
    <div className="graph-page">
      <GraphView
        route={route}
        graph={graph.data}
        components={components.data}
        impact={impacted}
        cycles={cycles.data}
        hot={hot}
        onChange={(next) => go({ ...route, ...next })}
        search={
          <>
            <button
              type="button"
              className="back"
              aria-label="Back to the previous step"
              title="Back to the previous step"
              disabled={first}
              onClick={() => void navigate(-1)}
            >
              ←
            </button>
            <Search
              snapshot={snapshot}
              graph={graph.data}
              onPick={(node) => go({ ...route, node, level: route.level === "system" ? "file" : route.level })}
            />
          </>
        }
      />
      <SidePanel
        route={route}
        components={components.data}
        impact={route.impact ? impact.data : undefined}
        onChange={select}
      />
    </div>
  );
}
