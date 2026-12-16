import { type ReactNode, useId } from "react";

/** One wording for every term of the product, shown in tooltips and in the guide. */
export const GLOSSARY = {
  snapshot: {
    name: "Snapshot",
    text: "One exact state of a repository: a commit, or a hash of the files when there is no commit. The same snapshot always gives the same graph.",
  },
  provenance: {
    name: "Provenance",
    text: "Where a link comes from: file, line and snapshot, the confidence, the extractor version and a hash of the source line. Every link in Graphora has it.",
  },
  resolved: {
    name: "Resolved",
    text: "A fact: the import is written in the code and its target file was found by the language's own rules.",
  },
  heuristic: {
    name: "Heuristic",
    text: "A likely link that the code does not state exactly, for example a frontend call matched to a backend route by its URL. Drawn dashed and called “likely”.",
  },
  unresolved: {
    name: "Unresolved",
    text: "An import whose target could not be determined (missing file, dynamic import, another project). Graphora never guesses: it is counted and shown, not linked.",
  },
  component: {
    name: "Component",
    text: "A group of files that follows the project's folders. A big folder opens into its subfolders; only a big flat folder is split by how its files import each other. Computed by code, the same for the same snapshot.",
  },
  impact: {
    name: "Impact",
    text: "Every file that depends on a file directly or through other files: what may break when the file changes. Each one comes with the chain of imports that proves it.",
  },
  cycle: {
    name: "Cycle",
    text: "Files that import each other in a loop. Cycles make modules hard to test, change or extract, and can fail at import time.",
  },
  hotspot: {
    name: "Hotspot",
    text: "A file that changes often and that many files depend on. Score = commits in the 12 months before the snapshot × files that depend on it.",
  },
  authors: {
    name: "Authors",
    text: "How many people changed the file in the history window (a bus-factor signal): 1 means only one person has touched it.",
  },
  fact: {
    name: "Verified fact",
    text: "A claim of the agents that plain code checked against the graph and the stored files: the file exists, the line holds the name, the link exists.",
  },
  likely: {
    name: "Likely",
    text: "A checked claim that rests on a heuristic link. True as far as the graph knows, not written in code.",
  },
  hypothesis: {
    name: "Hypothesis",
    text: "A claim the reviewer could not prove from the graph. It is shown apart from the facts, with the reason, and must not be relied on.",
  },
  mcp: {
    name: "MCP",
    text: "Model Context Protocol: an open standard that lets coding agents such as Claude Code or Cursor call external tools. Graphora serves its graph questions as MCP tools.",
  },
} as const;

export type TermKey = keyof typeof GLOSSARY;

/** A term whose explanation opens on hover and on keyboard focus (Tab) or tap; the Guide & glossary screen lists them all. */
export function Term({ k, children }: { k: TermKey; children?: ReactNode }) {
  const entry = GLOSSARY[k];
  const id = useId();
  return (
    <span className="term" tabIndex={0} aria-describedby={id}>
      {children ?? entry.name}
      <span className="term-tip" role="tooltip" id={id}>
        {entry.text}
      </span>
    </span>
  );
}
