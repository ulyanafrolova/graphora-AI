import { componentLabels, madeOf, missingLinks, nodeName } from "./names";

import type { Answer, Component, Files } from "@/api/types";

export interface ComponentPanelProps {
  component: Component | null;
  components: Answer;
  keyFiles: Answer | undefined;
  cycles: Answer | undefined;
  files: Files | undefined;
  onExpand?: () => void; // left out when the component is already open
  onAsk: (question: string) => void;
  onSelect: (id: string) => void;
}

export function ComponentPanel({
  component,
  components,
  keyFiles,
  cycles,
  files,
  onExpand,
  onAsk,
  onSelect,
}: ComponentPanelProps) {
  if (component === null) return null;
  const comps = components.components ?? [];
  const links = components.links ?? [];
  const members = new Set(component.files);
  const lines = new Map((files?.files ?? []).map((f) => [`file:${f.path}`, f.line_count]));
  const loc = component.files.reduce((sum, f) => sum + (lines.get(f) ?? 0), 0);
  const labels = new Map(componentLabels(comps.map((c) => c.name)).map((label, i) => [comps[i]?.id, label]));
  const byImports = (pairs: [string, number][]) =>
    pairs.sort(([a, x], [b, y]) => y - x || ((labels.get(a) ?? a) < (labels.get(b) ?? b) ? -1 : 1));
  const dependsOn = byImports(links.filter((l) => l.source === component.id).map((l) => [l.target, l.imports]));
  const usedBy = byImports(links.filter((l) => l.target === component.id).map((l) => [l.source, l.imports]));
  const parts = madeOf(component.files);

  const keyIndex = new Map((keyFiles?.items ?? []).map((item, i) => [item.node, i]));
  const best = (c: Component) => Math.min(...c.files.map((f) => keyIndex.get(f) ?? Infinity));
  const ranked = [...comps].sort((a, b) => best(a) - best(b) || (a.id < b.id ? -1 : 1));
  const rank = ranked.findIndex((c) => c.id === component.id) + 1;
  const keys = (keyFiles?.items ?? []).filter((item) => members.has(item.node)).slice(0, 5);

  const owner = new Map(comps.flatMap((c) => c.files.map((f) => [f, c] as const)));
  const issues = (cycles?.groups ?? [])
    .filter((g) => g.files.some((f) => members.has(f)))
    .map((g) => {
      const others = [...new Set(g.files.map((f) => owner.get(f)).filter((c) => c && c.id !== component.id))];
      const edges = `${g.cycle.length} ${g.cycle.length === 1 ? "edge" : "edges"}`;
      return others.length
        ? `Cycle with ${others.map((c) => c?.name).join(", ")} (${edges})`
        : `Cycle inside ${component.name} (${edges})`;
    });
  const missing = missingLinks(component.unresolved);

  return (
    <aside className="side-panel">
      <div className="label">Component</div>
      <h2>{component.name}</h2>
      <p className="muted">
        {component.file_count} {component.file_count === 1 ? "file" : "files"} · {loc} LOC
      </p>
      <div className="stats">
        <div className="stat" data-testid="depends-on">
          <span className="muted">Depends on</span>
          <strong>{dependsOn.length}</strong>
        </div>
        <div className="stat" data-testid="used-by">
          <span className="muted">Used by</span>
          <strong>{usedBy.length}</strong>
        </div>
        <div className="stat" data-testid="centrality">
          <span className="muted">Centrality</span>
          <strong>#{rank}</strong>
        </div>
      </div>
      {parts.length > 1 && (
        <>
          <div className="label">Made of</div>
          <p className="muted mono" data-testid="made-of">
            {parts.map(([name, n]) => `${name} ${n}`).join(" · ")}
          </p>
        </>
      )}
      {(
        [
          ["Depends on", "depends-on-list", dependsOn],
          ["Used by", "used-by-list", usedBy],
        ] as const
      ).map(
        ([title, id, rows]) =>
          rows.length > 0 && (
            <div key={id}>
              <div className="label">{title}</div>
              <ul className="rows" data-testid={id}>
                {rows.map(([other, imports]) => (
                  <li key={other}>
                    <button type="button" className="link mono" onClick={() => onSelect(other)}>
                      {labels.get(other) ?? other}
                    </button>
                    <span className="muted">
                      {imports} {imports === 1 ? "import" : "imports"}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          ),
      )}
      {keys.length > 0 && (
        <>
          <div className="label">Key files</div>
          <ul className="rows">
            {keys.map((k) => (
              <li key={k.node} data-testid="key-file">
                <button type="button" className="link mono" onClick={() => onSelect(k.node)}>
                  {nodeName(k.node)}
                </button>
                <span className="muted">in {k.transitive_dependents}</span>
              </li>
            ))}
          </ul>
        </>
      )}
      {issues.length > 0 && (
        <>
          <div className="label">Issues</div>
          {issues.map((text) => (
            <p key={text} className="issue">
              {text}
            </p>
          ))}
        </>
      )}
      {missing !== null && (
        <>
          <div className="label">Coverage</div>
          <p className="muted" data-testid="coverage">
            {missing}
          </p>
        </>
      )}
      <div className="actions">
        {onExpand && (
          <button type="button" className="primary" onClick={onExpand}>
            Expand component
          </button>
        )}
        <button type="button" onClick={() => onAsk(`Explain the ${component.name} component`)}>
          Ask about {component.name}
        </button>
      </div>
    </aside>
  );
}
