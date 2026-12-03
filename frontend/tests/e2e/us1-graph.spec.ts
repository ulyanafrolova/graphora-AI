import { expect, test } from "@playwright/test";

import { at, graphReady, nodesWith, snapshotOf } from "./helpers";

test("graph, impact and code on py-cycles", async ({ page, request }) => {
  const snap = await snapshotOf(request, "py-cycles");
  await page.goto(at("py-cycles", snap, "graph"));
  await graphReady(page);
  const components = (await (
    await request.get(`/api/v1/components?repository=py-cycles&snapshot=${encodeURIComponent(snap)}`)
  ).json()) as {
    components: { id: string; files: string[] }[];
  };
  await expect(page.getByTestId("graph")).toHaveAttribute("data-nodes", String(components.components.length));

  await page.goto(at("py-cycles", snap, "graph", "level=component&component=component%3A1&node=file%3Aloop%2Fa.py"));
  await graphReady(page);
  await page.getByRole("button", { name: "Impact mode" }).click();
  await expect(page.getByText("Impact mode", { exact: true }).first()).toBeVisible();
  const impact = (await (
    await request.get(
      `/api/v1/impact?repository=py-cycles&snapshot=${encodeURIComponent(snap)}&target=loop/a.py&limit=500`,
    )
  ).json()) as {
    items: { node: string }[];
  };
  // files of the open component light up themselves, the others through their collapsed component
  const shownAs = (node: string) => {
    const owner = components.components.find((c) => c.files.includes(node))?.id ?? node;
    return owner === "component:1" ? node : owner;
  };
  const expected = [...new Set(impact.items.map((i) => shownAs(i.node)))].sort();
  await expect.poll(() => nodesWith(page, "impacted")).toEqual(expected);

  await page.getByRole("button", { name: "Open code" }).click();
  await page.getByTestId("line-1").click();
  const graph = (await (
    await request.get(`/api/v1/graph?repository=py-cycles&snapshot=${encodeURIComponent(snap)}`)
  ).json()) as {
    edges: { source: string; line: number; extractor: string; snippet_hash: string }[];
  };
  const edge = graph.edges.find((e) => e.source === "file:loop/a.py" && e.line === 1);
  const provenance = page.getByTestId("provenance");
  await expect(provenance).toContainText(`loop/a.py:1@${snap.slice(0, 16)}`);
  await expect(provenance).toContainText(edge?.extractor ?? "missing");
  await expect(provenance).toContainText(edge?.snippet_hash ?? "missing");

  await page.reload();
  await expect(page.getByTestId("provenance")).toContainText(edge?.extractor ?? "missing");
});

test("file level shows externals, hide external removes them", async ({ page, request }) => {
  const snap = await snapshotOf(request, "mixed-fullstack");
  await page.goto(at("mixed-fullstack", snap, "graph", "level=file"));
  await graphReady(page);
  expect((await nodesWith(page, "external")).length).toBeGreaterThan(0);
  await page.getByLabel("Hide external").click();
  await expect(page.getByLabel("Hide external")).toBeChecked();
  await expect.poll(() => nodesWith(page, "external")).toEqual([]);
});

/// <reference lib="dom" />
test("a double click opens a component from the system and the file level", async ({ page, request }) => {
  const snap = await snapshotOf(request, "py-cycles");
  const center = (id: string) =>
    page.evaluate((id) => {
      const box = document.querySelector("[data-testid=graph]") as HTMLElement & {
        cy: { getElementById(id: string): { renderedPosition(): { x: number; y: number } } };
      };
      const p = box.cy.getElementById(id).renderedPosition();
      const r = box.getBoundingClientRect();
      return { x: r.left + p.x, y: r.top + p.y };
    }, id);
  for (const [level, node] of [
    ["system", "component:2"],
    ["file", "cluster:component:2"],
  ] as const) {
    await page.goto(at("py-cycles", snap, "graph", `level=${level}`));
    await graphReady(page);
    const { x, y } = await center(node);
    await page.mouse.dblclick(x, y);
    await expect(page).toHaveURL(/level=component&component=component%3A2/);
  }
});

test("the Component tab opens the selected component or the component of the selected file", async ({
  page,
  request,
}) => {
  const snap = await snapshotOf(request, "py-cycles");
  await page.goto(at("py-cycles", snap, "graph", "node=component%3A2"));
  await graphReady(page);
  await page.getByRole("tab", { name: "Component" }).click();
  await expect(page).toHaveURL(/level=component&component=component%3A2/);
  await page.goto(at("py-cycles", snap, "graph", "level=file&node=file%3Aloop%2Fa.py"));
  await graphReady(page);
  await page.getByRole("tab", { name: "Component" }).click();
  await expect(page).toHaveURL(/level=component&component=component%3A1&node=file%3Aloop%2Fa.py/);
});

test("an open component keeps its links quiet until a file is selected", async ({ page, request }) => {
  const snap = await snapshotOf(request, "py-cycles");
  await page.goto(at("py-cycles", snap, "graph", "level=component&component=component%3A1&node=file%3Aloop%2Fa.py"));
  await graphReady(page);
  const links = await page.evaluate(() => {
    const box = document.querySelector("[data-testid=graph]") as HTMLElement & {
      cy: { edges(): { map<T>(f: (e: { id(): string; classes(): string[] }) => T): T[] } };
    };
    return box.cy.edges().map((e) => [e.id(), e.classes()] as const);
  });
  const touching = links.filter(([id]) => id.includes("file:loop/a.py"));
  const other = links.filter(([id]) => !id.includes("file:loop/a.py") && !id.startsWith("component:"));
  expect(touching.length).toBeGreaterThan(0);
  for (const [, cls] of touching) expect(cls).toContain("focus");
  for (const [, cls] of other) expect(cls).toEqual(expect.arrayContaining(["quiet", "faded"]));
});
