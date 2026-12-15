import { Link, NavLink } from "react-router";

import { DEFAULT, snapshotOf, toPath, type RouteState, type Screen } from "@/state/route";

interface NavItem {
  label: string;
  screen: Screen | "import";
  hint: string;
  planned?: boolean;
}

const SECTIONS: { title: string; items: NavItem[] }[] = [
  {
    title: "Project",
    items: [
      { label: "Import", screen: "import", hint: "Analyze a GitHub repository or a ZIP archive" },
      { label: "Dependency graph", screen: "graph", hint: "The map: components, files and the imports between them" },
      { label: "Code & evidence", screen: "code", hint: "Source files with the import lines every link comes from" },
    ],
  },
  {
    title: "AI agents",
    items: [
      { label: "Ask agents", screen: "ask", hint: "Questions in plain language; every statement is checked against the graph" },
      { label: "Agent trace", screen: "trace", hint: "Every step of the last answer: tool calls, claims and the reviewer's verdicts" },
    ],
  },
  {
    title: "Insights",
    items: [
      { label: "Cycles", screen: "cycles", hint: "Files that import each other in a loop" },
      { label: "Hotspots", screen: "hotspots", hint: "Files that change often and that many files depend on" },
      { label: "Change impact", screen: "pr-impact", hint: "What a set of changed files can break, and the tests to run" },
      { label: "Security", screen: "security", hint: "Planned: not available in this version", planned: true },
    ],
  },
  {
    title: "Integrations",
    items: [{ label: "MCP for agents", screen: "mcp", hint: "Connect Claude Code, Cursor or another coding agent to this graph" }],
  },
  { title: "Help", items: [{ label: "Guide & glossary", screen: "guide", hint: "Where to start and what every term means" }] },
];

export function Sidebar({ route, current }: { route: RouteState | null; current: Screen | null }) {
  return (
    <aside className="sidebar">
      <nav>
        {SECTIONS.map((section) => (
          <div key={section.title} className="section">
            <div className="label">{section.title}</div>
            {section.items.map(({ label, screen, hint, planned }) => {
              const text = (
                <>
                  {label}
                  {planned && <span className="tag">planned</span>}
                </>
              );
              if (screen === "import") {
                return (
                  <NavLink key={label} to="/import" className="item" title={hint}>
                    {text}
                  </NavLink>
                );
              }
              if (route === null) {
                return (
                  <span key={label} className="item disabled" aria-disabled="true" title={`${hint}. Import or choose a snapshot first.`}>
                    {text}
                  </span>
                );
              }
              const to = toPath({ ...DEFAULT, ...snapshotOf(route), screen });
              return (
                <Link key={label} to={to} className="item" title={hint} aria-current={current === screen ? "page" : undefined}>
                  {text}
                </Link>
              );
            })}
          </div>
        ))}
      </nav>
      {route === null && <p className="footnote hint">Import a repository or choose a snapshot above to open these screens.</p>}
      <p className="footnote">
        Code is never executed.
        <br />
        Read-only agents.
      </p>
    </aside>
  );
}
