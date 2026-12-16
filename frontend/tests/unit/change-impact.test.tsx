import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { expect, test } from "vitest";

import type { Answer, Edge } from "@/api/types";
import { ChangeImpactView, parsePaths, similarPaths } from "@/insights/ChangeImpactPage";
import { DEFAULT, type RouteState } from "@/state/route";

const ROUTE: RouteState = { ...DEFAULT, repository: "shop", snapshot: "abc", screen: "pr-impact" };

const edge = (source: string, target: string, line: number, confidence: Edge["confidence"] = "resolved") =>
  ({ id: `${source}:${line}`, source: `file:${source}`, target: `file:${target}`, line, confidence, type: "imports" }) as unknown as Edge;

const link = (source: string, target: string, line: number, confidence: "resolved" | "heuristic" = "resolved") => ({
  source: `file:${source}`,
  target: `file:${target}`,
  confidence,
  type_only: false,
  edges: [edge(source, target, line, confidence)],
  via: [],
});

const ANSWER: Answer = {
  snapshot: "abc",
  question: "change_impact",
  target: null,
  options: { targets: ["README.md", "auth.py"] },
  total: 3,
  truncated: true,
  changed: ["file:auth.py"],
  not_in_graph: [{ path: "README.md", status: "not_in_snapshot" }],
  tests: ["file:tests/test_api.py"],
  completeness: { unresolved_imports: 2, not_analyzed_files: 0, files_with_errors: 0 },
  items: [
    { node: "file:api.py", kind: "file", confidence: "resolved", type_only: false, distance: 1, chain: [link("api.py", "auth.py", 3)] },
    {
      node: "file:web/login.ts",
      kind: "file",
      confidence: "heuristic",
      type_only: false,
      distance: 2,
      chain: [link("web/login.ts", "api.py", 9, "heuristic"), link("api.py", "auth.py", 3)],
    },
  ],
};

const COMPONENTS: Answer = {
  snapshot: "abc",
  question: "components",
  target: null,
  options: {},
  total: 2,
  truncated: false,
  components: [
    { id: "c1", name: "backend", files: ["file:api.py", "file:auth.py"], file_count: 2, has_cycle: false },
    { id: "c2", name: "web", files: ["file:web/login.ts"], file_count: 1, has_cycle: false },
  ],
  links: [],
};

test("pasted text becomes sorted unique paths", () => {
  expect(parsePaths(" M src/b.py\n?? new.ts\n\n# comment\nsrc/a.py\nsrc/a.py\nR  old.py -> src/c.py\n+++ b/src/d.py\na/keep.py\n./e.py\r\n")).toEqual([
    "a/keep.py",
    "e.py",
    "new.ts",
    "src/a.py",
    "src/b.py",
    "src/c.py",
    "src/d.py",
  ]);
  expect(parsePaths("  \n")).toEqual([]);
});

test("affected files show distance, confidence and the chain of import lines", () => {
  render(
    <MemoryRouter>
      <ChangeImpactView answer={ANSWER} components={COMPONENTS} route={ROUTE} />
    </MemoryRouter>,
  );
  const rows = screen.getAllByTestId("affected");
  expect(rows).toHaveLength(2);
  expect(within((rows[0] as HTMLElement)).getByText("resolved")).toBeInTheDocument();
  expect(within((rows[1] as HTMLElement)).getByText("likely")).toBeInTheDocument();
  expect(within((rows[1] as HTMLElement)).getByRole("link", { name: "web/login.ts:9" })).toHaveAttribute(
    "href",
    "/r/shop/abc/code?path=web%2Flogin.ts&line=9",
  );
  expect(within((rows[0] as HTMLElement)).getByRole("link", { name: "api.py" })).toHaveAttribute("href", "/r/shop/abc/graph?level=component&node=file%3Aapi.py");
  // a likely file is never counted with the proven ones
  expect(screen.getByText("Of them only likely (of the 2 shown)").nextSibling).toHaveTextContent("1");
  expect(screen.getByText(/Showing the nearest 2 of 3/)).toBeInTheDocument();
});

test("paths without a node, tests to run and completeness are stated", () => {
  render(
    <MemoryRouter>
      <ChangeImpactView answer={ANSWER} components={COMPONENTS} route={ROUTE} />
    </MemoryRouter>,
  );
  expect(screen.getByTestId("not-in-graph")).toHaveTextContent("README.md");
  expect(screen.getByTestId("not-in-graph")).toHaveTextContent("not in this snapshot");
  expect(screen.getByTestId("tests-to-run")).toHaveTextContent("tests/test_api.py");
  expect(screen.getByText(/2 imports of this snapshot are/)).toBeInTheDocument();
  expect(screen.getByText("~1 likely")).toBeInTheDocument();
});

test("when no given path is in the graph, nothing is claimed", () => {
  render(
    <MemoryRouter>
      <ChangeImpactView answer={{ ...ANSWER, changed: [], total: 0, truncated: false, items: [], tests: [] }} components={COMPONENTS} route={ROUTE} />
    </MemoryRouter>,
  );
  expect(screen.getByTestId("none-in-graph")).toBeInTheDocument();
  expect(screen.queryByText("Nothing in this snapshot depends on the changed files.")).toBeNull();
  expect(screen.queryByText("no test file imports the changed files")).toBeNull();
});

test("nothing affected is said plainly", () => {
  render(
    <MemoryRouter>
      <ChangeImpactView answer={{ ...ANSWER, total: 0, truncated: false, items: [], tests: [] }} components={COMPONENTS} route={ROUTE} />
    </MemoryRouter>,
  );
  expect(screen.getByText("Nothing in this snapshot depends on the changed files.")).toBeInTheDocument();
  expect(screen.getByText("no test file imports the changed files")).toBeInTheDocument();
});

test("a short path is matched to files of the graph by its ending, then by its file name", () => {
  const files = ["src/b/helper.ts", "src/a/helper.ts", "src/a/helpers.test.ts", "src/a/other.ts"];
  expect(similarPaths("helper.ts", files)).toEqual(["src/a/helper.ts", "src/b/helper.ts"]);
  expect(similarPaths("a/helper.ts", files)).toEqual(["src/a/helper.ts", "src/b/helper.ts"]);
  expect(similarPaths("missing.py", files)).toEqual([]);
});
