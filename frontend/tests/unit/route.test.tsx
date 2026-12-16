import { describe, expect, test } from "vitest";

import { DEFAULT, fileOnGraph, parseRoute, showSelected, switchSnapshot, toPath, type RouteState } from "@/state/route";

const full: RouteState = {
  ...DEFAULT,
  repository: "github.com/o/r",
  snapshot: "content:abc",
  screen: "graph",
  level: "component",
  component: "component:2",
  node: "file:src/a b.py",
  impact: true,
  hide: ["external", "tests"],
};

test("round trip through the address", () => {
  const path = toPath(full);
  expect(path).toBe(
    "/r/github.com%2Fo%2Fr/content%3Aabc/graph?level=component&component=component%3A2&node=file%3Asrc%2Fa%20b.py&impact=on&hide=external%2Ctests",
  );
  const [pathname, search] = path.split("?");
  expect(parseRoute(pathname ?? "", `?${search}`)).toEqual(full);
});

test("defaults are left out of the address", () => {
  expect(toPath({ ...DEFAULT, repository: "r", snapshot: "s", screen: "graph" })).toBe("/r/r/s/graph");
});

test("code view keeps path and line", () => {
  const state = { ...DEFAULT, repository: "r", snapshot: "s", screen: "code" as const, path: "src/x.py", line: 12 };
  expect(parseRoute("/r/r/s/code", "?path=src%2Fx.py&line=12")).toEqual(state);
  expect(toPath(state)).toBe("/r/r/s/code?path=src%2Fx.py&line=12");
});

test("unknown values fall back to defaults", () => {
  const parsed = parseRoute("/r/r/s/graph", "?level=galaxy&impact=maybe&hide=tests,nonsense&line=x");
  expect(parsed).toEqual({ ...DEFAULT, repository: "r", snapshot: "s", screen: "graph", hide: ["tests"] });
});

test("unknown screens and other paths are not snapshot routes", () => {
  expect(parseRoute("/r/r/s/nope", "")).toBeNull();
  expect(parseRoute("/import", "")).toBeNull();
  expect(parseRoute("/r/r", "")).toBeNull();
});

test("every screen parses", () => {
  for (const screen of [
    "graph",
    "code",
    "ask",
    "trace",
    "cycles",
    "hotspots",
    "pr-impact",
    "security",
    "mcp",
  ] as const) {
    expect(parseRoute(`/r/r/s/${screen}`, "")?.screen).toBe(screen);
  }
});

test("switching snapshot keeps a node that exists and clears the rest", () => {
  const kept = switchSnapshot(full, "github.com/o/r", "content:def", () => true);
  expect(kept.note).toBeNull();
  expect(kept.state).toMatchObject({
    snapshot: "content:def",
    node: "file:src/a b.py",
    component: null,
    impact: false,
    level: "system",
  });
  const cleared = switchSnapshot(full, "github.com/o/r", "content:def", () => false);
  expect(cleared.note).toBe("selection cleared: not in this snapshot");
  expect(cleared.state.node).toBeNull();
});

describe("a file opened on the graph", () => {
  const COMPONENTS = [
    { id: "component:api", files: ["file:api/a.py", "file:api/b.py"] },
    { id: "component:core", files: ["file:core/c.py"] },
  ];
  const at = { repository: "shop", snapshot: "abc" };

  test("the link opens the component level with the file selected", () => {
    expect(toPath(fileOnGraph(at, "file:api/a.py"))).toBe("/r/shop/abc/graph?level=component&node=file%3Aapi%2Fa.py");
  });

  test("the component that holds the file is opened", () => {
    expect(showSelected(fileOnGraph(at, "file:core/c.py"), COMPONENTS).component).toBe("component:core");
    // also when another component is open: a file picked from a list is never left undrawn
    const open = { ...fileOnGraph(at, "file:core/c.py"), component: "component:api" };
    expect(showSelected(open, COMPONENTS).component).toBe("component:core");
  });

  test("a file no component lists is shown on the file level", () => {
    expect(showSelected(fileOnGraph(at, "file:lost.py"), COMPONENTS)).toMatchObject({ level: "file", component: null });
  });

  test("other routes are left as they are", () => {
    const system = { ...fileOnGraph(at, "file:api/a.py"), level: "system" as const };
    expect(showSelected(system, COMPONENTS)).toBe(system);
    const component = { ...fileOnGraph(at, "file:api/a.py"), node: "component:api", component: "component:api" };
    expect(showSelected(component, COMPONENTS)).toBe(component);
  });
});
