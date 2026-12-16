import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";

import "./insights.css";

import { ApiError, apiPost } from "@/api/client";
import { useComponents, useHotspots, useKeyFiles } from "@/api/queries";
import type { Answer, Item } from "@/api/types";
import { impactByComponent } from "@/graph/ImpactPanel";
import { nodeName } from "@/graph/names";
import { paletteColor } from "@/graph/style";
import { ErrorState } from "@/shell/ErrorState";
import { Term } from "@/shell/Term";
import { DEFAULT, fileOnGraph, snapshotOf, toPath, type RouteState } from "@/state/route";

const KEY = "graphora.changed";

const WHY: Record<string, string> = {
  not_in_snapshot: "not in this snapshot (new, deleted or renamed)",
  detected_only: "its language is detected only, not analyzed",
  not_code: "not code",
  invalid_path: "not a repository-relative path",
  ambiguous: "matches more than one node",
  excluded_dir: "in a skipped folder",
  nested_repository: "in a nested repository",
  symlink: "a symlink",
  minified: "minified",
  unreadable_dir: "in an unreadable folder",
};

/** Paths from pasted text: one per line; `git status` marks and diff prefixes are dropped. */
export function parsePaths(text: string): string[] {
  const paths = text
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter((line) => line !== "" && !line.startsWith("#"))
    .map((line) => line.replace(/^(?:[MADRCU?!]{1,2}|modified:|new file:|deleted:)\s+/, ""))
    .map((line) => (line.includes(" -> ") ? (line.split(" -> ").pop() ?? line) : line))
    // only a diff header carries the a/ b/ prefixes; a real top-level folder named a or b is kept
    .map((line) => line.replace(/^(?:\+\+\+|---) [ab]\//, "").replace(/^\.\//, ""));
  return [...new Set(paths)].sort();
}

/** Files of the graph a short or mistyped path may mean: the same ending first, then the same file name. */
export function similarPaths(path: string, files: string[], limit = 5): string[] {
  const asked = path.toLowerCase();
  const name = asked.split("/").pop() ?? asked;
  const ending = files.filter((f) => f.toLowerCase().endsWith(`/${asked}`));
  const named = files.filter((f) => !ending.includes(f) && (f.toLowerCase().split("/").pop() ?? "").includes(name));
  return [...ending.sort(), ...named.sort()].slice(0, limit);
}

function remembered(route: RouteState): string {
  try {
    return sessionStorage.getItem(`${KEY}:${route.repository}@${route.snapshot}`) ?? "";
  } catch {
    return "";
  }
}

function remember(route: RouteState, text: string): void {
  try {
    sessionStorage.setItem(`${KEY}:${route.repository}@${route.snapshot}`, text);
  } catch {
    // storage unavailable
  }
}

/** `a.py:3 → b.py:7 → target.py`: the import lines that connect an affected file to a changed one. */
function Chain({ item, route }: { item: Item; route: RouteState }) {
  const last = item.chain[item.chain.length - 1];
  return (
    <span className="chain mono">
      {item.chain.map((link) => {
        const e = link.edges[0];
        if (!e) return null;
        const path = nodeName(e.source);
        return (
          <span key={`${link.source}->${link.target}`}>
            <Link
              to={toPath({ ...DEFAULT, ...snapshotOf(route), screen: "code", path, line: e.line })}
              title="Open the import line"
            >
              {`${path}:${e.line}`}
            </Link>
            {" → "}
          </span>
        );
      })}
      {last && <span>{nodeName(last.target)}</span>}
    </span>
  );
}

export function ChangeImpactView({
  answer,
  components,
  route,
}: {
  answer: Answer;
  components: Answer | undefined;
  route: RouteState;
}) {
  const items = answer.items ?? [];
  const rows = components ? impactByComponent(answer, components) : [];
  const max = Math.max(1, ...rows.map((r) => r.resolved + r.heuristic));
  const likely = items.filter((i) => i.confidence === "heuristic").length;
  const shown = answer.truncated ? ` (of the ${items.length} shown)` : "";
  const none = (answer.changed?.length ?? 0) === 0;
  const tests = answer.tests ?? [];
  const missing = answer.not_in_graph ?? [];
  const graphLink = (node: string) => toPath(fileOnGraph(route, node));
  return (
    <div data-testid="change-impact-result">
      <div className="stats four">
        <div className="stat">
          <span className="muted">Changed files in the graph</span>
          <strong>{answer.changed?.length ?? 0}</strong>
        </div>
        <div className="stat">
          <span className="muted">Affected files</span>
          <strong>{answer.total}</strong>
        </div>
        <div className="stat">
          <span className="muted">Of them only likely{shown}</span>
          <strong className={likely ? "heuristic-text" : ""}>{likely}</strong>
        </div>
        <div className="stat">
          <span className="muted">Tests to run</span>
          <strong>{tests.length}</strong>
        </div>
      </div>
      {missing.length > 0 && (
        <section className="panel">
          <h2 className="label">Not in the graph · {missing.length}</h2>
          <p className="muted">A path is written in full from the repository root, like src/app/auth.py.</p>
          <ul className="rows" data-testid="not-in-graph">
            {missing.map((m) => (
              <li key={m.path}>
                <span className="mono">{m.path}</span>
                <span className="muted">{WHY[m.status] ?? m.status}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
      <div className="change-grid">
        <section className="panel">
          <h2 className="label">Affected files · nearest first</h2>
          {none ? (
            <p className="muted" data-testid="none-in-graph">
              None of the given paths is a file of this graph, so nothing can be said about what depends on them.
            </p>
          ) : answer.total === 0 ? (
            <p className="muted">Nothing in this snapshot depends on the changed files.</p>
          ) : (
            <table className="risks affected">
              <thead>
                <tr>
                  <th>File</th>
                  <th title="Import steps to the nearest changed file">Steps</th>
                  <th>Confidence</th>
                  <th>Why — the chain of imports</th>
                </tr>
              </thead>
              <tbody>
                {items.map((i) => (
                  <tr key={i.node} data-testid="affected">
                    <td className="file">
                      <Link className="mono" to={graphLink(i.node)} title="Show on the graph">
                        {nodeName(i.node)}
                      </Link>
                    </td>
                    <td>{i.distance}</td>
                    <td>
                      <span className={`pill ${i.confidence}`}>
                        {i.confidence === "heuristic" ? "likely" : "resolved"}
                      </span>
                      {i.type_only && <span className="pill">type-only</span>}
                    </td>
                    <td>
                      <Chain item={i} route={route} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {answer.truncated && (
            <p className="muted">
              Showing the nearest {items.length} of {answer.total}. “Affected files” and “Tests to run” count all of
              them; “only likely” and “By component” count the shown ones.
            </p>
          )}
          {answer.completeness && answer.completeness.unresolved_imports > 0 && (
            <p className="muted">
              Completeness: {answer.completeness.unresolved_imports} imports of this snapshot are{" "}
              <Term k="unresolved">unresolved</Term>, so a dependent may be missing; none is invented.
            </p>
          )}
        </section>
        <div className="change-side">
          <section className="panel">
            <h2 className="label">By component{shown}</h2>
            {rows.length === 0 ? (
              <p className="muted">none</p>
            ) : (
              <ul className="bars">
                {rows.map((r) => (
                  <li key={r.id}>
                    <span>{r.name}</span>
                    <span className={r.resolved === 0 ? "heuristic-text" : ""}>
                      {r.resolved > 0 ? r.resolved : ""}
                      {r.heuristic > 0 ? `${r.resolved > 0 ? " + " : ""}~${r.heuristic} likely` : ""}
                    </span>
                    <i
                      aria-hidden="true"
                      style={{
                        width: `${(100 * (r.resolved + r.heuristic)) / max}%`,
                        background: r.resolved === 0 ? "var(--heuristic)" : paletteColor(r.color),
                      }}
                    />
                  </li>
                ))}
              </ul>
            )}
          </section>
          <section className="panel">
            <h2 className="label">Tests to run · {tests.length}</h2>
            <p className="muted">Test files among the changed and affected files.</p>
            <ul className="rows" data-testid="tests-to-run">
              {tests.map((t) => (
                <li key={t}>
                  <Link className="mono" to={graphLink(t)}>
                    {nodeName(t)}
                  </Link>
                </li>
              ))}
              {tests.length === 0 && (
                <li className="muted">
                  {none ? "nothing to say: no given path is in the graph" : "no test file imports the changed files"}
                </li>
              )}
            </ul>
            {tests.length > 0 && (
              <button type="button" onClick={() => void navigator.clipboard.writeText(tests.map(nodeName).join("\n"))}>
                Copy test paths
              </button>
            )}
          </section>
        </div>
      </div>
    </div>
  );
}

export function ChangeImpactPage({ route }: { route: RouteState }) {
  const snapshot = snapshotOf(route);
  const [text, setText] = useState(() => remembered(route));
  const [asked, setAsked] = useState<string[] | null>(() => {
    const paths = parsePaths(remembered(route));
    return paths.length ? paths : null;
  });
  const components = useComponents(snapshot);
  const keyFiles = useKeyFiles(snapshot);
  const hotspots = useHotspots(snapshot);
  const answer = useQuery<Answer, ApiError>({
    queryKey: ["change_impact", snapshot, asked],
    queryFn: () => apiPost<Answer>("change_impact", { ...snapshot, targets: asked, limit: 500 }),
    enabled: asked !== null,
  });
  const run = (value: string) => {
    const paths = parsePaths(value);
    remember(route, value);
    setAsked(paths.length ? paths : null);
  };
  const replace = (from: string, to: string) => {
    const value = parsePaths(text)
      .map((p) => (p === from ? to : p))
      .join("\n");
    setText(value);
    run(value);
  };
  const files = (components.data?.components ?? []).flatMap((c) => c.files).map(nodeName);
  const suggestions = (answer.data?.not_in_graph ?? [])
    .map((m) => ({ path: m.path, similar: similarPaths(m.path, files) }))
    .filter((m) => m.similar.length > 0);
  const example = (hotspots.data?.items?.length ? hotspots.data.items : (keyFiles.data?.items ?? []))
    .slice(0, 2)
    .map((i) => nodeName(i.node));

  return (
    <div className="insight-page">
      <header className="insight-head">
        <div>
          <h1>Change impact</h1>
          <p className="muted">
            What a set of changed files can break, and the tests to run — for this <Term k="snapshot">snapshot</Term>.
          </p>
        </div>
      </header>
      <form
        className="panel change-form"
        onSubmit={(e) => {
          e.preventDefault();
          run(text);
        }}
      >
        <label htmlFor="changed-paths" className="label">
          Changed files
        </label>
        <textarea
          id="changed-paths"
          className="mono"
          rows={5}
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder={"src/app/auth.py\nsrc/app/models/user.py"}
        />
        {suggestions.map((m) => (
          <div key={m.path} className="suggest" role="status" data-testid="suggestions">
            <span className="muted">
              <span className="mono">{m.path}</span> is not a full path — did you mean
            </span>
            {m.similar.map((to) => {
              const cut = to.lastIndexOf("/") + 1;
              return (
                <button
                  key={to}
                  type="button"
                  className="mono"
                  title="Use this path"
                  onClick={() => replace(m.path, to)}
                >
                  <span className="dir">{to.slice(0, cut)}</span>
                  <span className="name">{to.slice(cut)}</span>
                  <span className="use" aria-hidden="true">
                    ↵
                  </span>
                </button>
              );
            })}
          </div>
        ))}
        <p className="muted small">
          Full paths from the repository root, one per line — or paste <code>git diff --name-only main...HEAD</code>.
        </p>
        <div className="actions">
          <button type="submit" className="primary" disabled={parsePaths(text).length === 0}>
            Show impact
          </button>
          {example.length > 0 && (
            <button
              type="button"
              onClick={() => {
                const value = example.join("\n");
                setText(value);
                run(value);
              }}
            >
              Try with the most depended-on files
            </button>
          )}
        </div>
      </form>
      {asked === null && (
        <section className="panel">
          <h2 className="label">How to read the result</h2>
          <ul className="plain">
            <li>
              <strong>Affected files</strong> import a changed file directly (1 step) or through other files.
            </li>
            <li>
              <span className="pill resolved">resolved</span> — every link of the chain is written in code;{" "}
              <span className="pill heuristic">likely</span> — at least one link is a{" "}
              <Term k="heuristic">heuristic</Term>.
            </li>
            <li>This reads one snapshot: it does not fetch a pull request or compare two commits.</li>
          </ul>
        </section>
      )}
      {answer.error && <ErrorState error={answer.error} onRetry={() => void answer.refetch()} />}
      {asked !== null && answer.isPending && <p className="muted">computing impact…</p>}
      {answer.data && <ChangeImpactView answer={answer.data} components={components.data} route={route} />}
    </div>
  );
}
