import { expect, test } from "@playwright/test";

import { at, snapshotOf } from "./helpers";

test("the MCP page lists the tools of the service", async ({ page, request }) => {
  const info = (await (await request.get("/api/v1/info")).json()) as { mcp_tools: { name: string }[] };
  const snap = await snapshotOf(request, "py-cycles");
  await page.goto(at("py-cycles", snap, "mcp"));
  await expect(page.getByTestId("mcp-tool").locator("code")).toHaveText(info.mcp_tools.map((t) => t.name));
  await expect(page.getByText(`--repository py-cycles --snapshot ${snap}`).first()).toBeVisible();
});

test("Security shows the planned placeholder", async ({ page, request }) => {
  const snap = await snapshotOf(request, "py-cycles");
  await page.goto(at("py-cycles", snap, "security"));
  await expect(page.getByRole("heading", { name: /Security/ })).toBeVisible();
  await expect(page.getByText("not available in this version", { exact: false })).toBeVisible();
  await expect(page.locator("main canvas")).toHaveCount(0);
});

test("Change impact answers for pasted paths, with evidence and tests to run", async ({ page, request }) => {
  const snap = await snapshotOf(request, "py-cycles");
  await page.goto(at("py-cycles", snap, "pr-impact"));
  await page.getByLabel(/Changed files/).fill(" M loop/a.py\nREADME.md\n");
  await page.getByRole("button", { name: "Show impact" }).click();
  await expect(page.getByTestId("affected")).toHaveCount(3);
  await expect(page.getByTestId("affected").first()).toContainText("loop/c.py");
  await expect(page.getByTestId("not-in-graph")).toContainText("README.md");
  await page.getByTestId("affected").first().getByRole("link", { name: "loop/c.py:1" }).click();
  await expect(page).toHaveURL(/\/code\?path=loop%2Fc\.py&line=1/);
});

test("the guide explains every term", async ({ page, request }) => {
  const snap = await snapshotOf(request, "py-cycles");
  await page.goto(at("py-cycles", snap, "guide"));
  await expect(page.getByRole("heading", { name: "How to read Graphora" })).toBeVisible();
  await expect(page.getByTestId("glossary-term")).toHaveCount(14);
});
