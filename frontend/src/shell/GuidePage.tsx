import { Link } from "react-router";

import { Legend } from "./Legend";
import { GLOSSARY, type TermKey } from "./Term";

import { DEFAULT, snapshotOf, toPath, type RouteState, type Screen } from "@/state/route";

const STEPS: { screen: Screen; title: string; text: string }[] = [
  {
    screen: "graph",
    title: "1. Read the map",
    text: "Start at the system level: one circle per component, one line per bundle of imports. Click a component to open it, then a file to see what it imports and what imports it.",
  },
  {
    screen: "graph",
    title: "2. Ask “what breaks?”",
    text: "Select a file and switch on Impact mode: every file that depends on it lights up, with the chain of imports that proves it.",
  },
  {
    screen: "pr-impact",
    title: "3. Check a whole change",
    text: "Paste the files of a pull request into Change impact to get the affected files and the tests to run.",
  },
  {
    screen: "hotspots",
    title: "4. Find the risky places",
    text: "Hotspots are files that change often and are depended on by many; Cycles are files that import each other in a loop.",
  },
  {
    screen: "ask",
    title: "5. Ask the agents",
    text: "Ask in plain language. Every statement is checked by code against the graph: you get verified facts with file:line, and anything unproven is labelled a hypothesis.",
  },
  {
    screen: "mcp",
    title: "6. Give the map to your coding agent",
    text: "Connect Claude Code or Cursor over MCP, so the agent asks the graph instead of searching the repository.",
  },
];

const TERMS: TermKey[] = [
  "snapshot",
  "provenance",
  "resolved",
  "heuristic",
  "unresolved",
  "component",
  "impact",
  "cycle",
  "hotspot",
  "authors",
  "fact",
  "likely",
  "hypothesis",
  "mcp",
];

export function GuidePage({ route }: { route: RouteState }) {
  return (
    <div className="guide-page">
      <header>
        <h1>How to read Graphora</h1>
        <p className="muted">
          Graphora computes a dependency graph of one snapshot without a language model and without running the code.
          Everything on these screens is either a fact with a source line, or clearly marked as not proven.
        </p>
      </header>
      <section className="panel">
        <h2 className="label">Where to start</h2>
        <ol className="guide-steps">
          {STEPS.map((s) => (
            <li key={s.title}>
              <Link to={toPath({ ...DEFAULT, ...snapshotOf(route), screen: s.screen })}>{s.title}</Link>
              <p className="muted">{s.text}</p>
            </li>
          ))}
        </ol>
      </section>
      <section className="panel">
        <h2 className="label">Three levels of confidence</h2>
        <table className="guide-table">
          <thead>
            <tr>
              <th>Level</th>
              <th>How it is drawn</th>
              <th>What it means</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>
                <span className="pill resolved">resolved</span>
              </td>
              <td>
                <Legend only={["resolved"]} />
              </td>
              <td>{GLOSSARY.resolved.text}</td>
            </tr>
            <tr>
              <td>
                <span className="pill heuristic">heuristic · likely</span>
              </td>
              <td>
                <Legend only={["heuristic"]} />
              </td>
              <td>{GLOSSARY.heuristic.text}</td>
            </tr>
            <tr>
              <td>
                <span className="pill">unresolved</span>
              </td>
              <td>
                <Legend only={["unresolved"]} />
              </td>
              <td>{GLOSSARY.unresolved.text}</td>
            </tr>
          </tbody>
        </table>
      </section>
      <section className="panel">
        <h2 className="label">Glossary</h2>
        <dl className="glossary">
          {TERMS.map((k) => (
            <div key={k} data-testid="glossary-term">
              <dt>{GLOSSARY[k].name}</dt>
              <dd>{GLOSSARY[k].text}</dd>
            </div>
          ))}
        </dl>
      </section>
    </div>
  );
}
