import "./integrations.css";

/** Security stays in the navigation as a planned screen: no sample data, no results that were not computed. */
export function SecurityPlanned() {
  return (
    <div className="not-available">
      <h1>
        Security <span className="pill heuristic">planned</span>
      </h1>
      <p className="muted">
        This screen is not available in this version of Graphora. Nothing here was computed, and Graphora makes no
        security statement about the analyzed repository.
      </p>
      <section className="panel">
        <h2 className="label">Planned</h2>
        <ul className="plain">
          <li>Attack surface: paths in the graph from HTTP routes to risky calls (eval, subprocess, raw SQL).</li>
          <li>Reachability of vulnerable packages: advisories checked against what the code really imports.</li>
        </ul>
        <p className="muted">
          Both need facts the graph does not hold yet (calls inside a file, package versions), so they are not
          approximated here.
        </p>
      </section>
      <section className="panel">
        <h2 className="label">What holds today — for Graphora itself</h2>
        <ul className="plain">
          <li>Analyzed code is never executed; project files are read as data.</li>
          <li>Archives are extracted with path-traversal, zip-bomb and symlink protection, within size and time limits.</li>
          <li>Agent and MCP tools are read-only.</li>
          <li>File contents are given to the model as data, never as instructions.</li>
        </ul>
      </section>
    </div>
  );
}
