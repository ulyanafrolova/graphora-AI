// Real screenshots of a running Graphora (`graphora serve`), for the docs and the presentation.
// usage: node scripts/shots.mjs <out dir> <repository> <snapshot> [base url] [file path to select]
import { mkdirSync } from "node:fs";
import { chromium } from "@playwright/test";

const [out, repository, snapshot, base = "http://127.0.0.1:8000", file = ""] = process.argv.slice(2);
if (!out || !repository || !snapshot) {
  console.error("usage: node scripts/shots.mjs <out dir> <repository> <snapshot> [base url] [file]");
  process.exit(2);
}
mkdirSync(out, { recursive: true });
const r = `${base}/r/${encodeURIComponent(repository)}/${encodeURIComponent(snapshot)}`;
const q = (params) => new URLSearchParams(params).toString();
const pages = [
  ["01-import", `${base}/import`],
  ["02-graph-system", `${r}/graph`],
  ["03-graph-files", `${r}/graph?level=file`],
  ...(file
    ? [
        ["04-graph-file-selected", `${r}/graph?${q({ level: "file", node: `file:${file}` })}`],
        ["05-graph-impact", `${r}/graph?${q({ level: "file", node: `file:${file}`, impact: "on" })}`],
        ["06-code", `${r}/code?${q({ path: file })}`],
      ]
    : [["06-code", `${r}/code`]]),
  ["07-ask", `${r}/ask`],
  ["08-trace", `${r}/trace`],
  ["09-cycles", `${r}/cycles`],
  ["10-hotspots", `${r}/hotspots`],
  ["11-change-impact", `${r}/pr-impact`],
  ["12-security", `${r}/security`],
  ["13-mcp", `${r}/mcp`],
  ["14-guide", `${r}/guide`],
];

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 });
const problems = [];
page.on("console", (m) => m.type() === "error" && problems.push(`console: ${m.text()}`));
page.on("pageerror", (e) => problems.push(`page: ${e.message}`));
for (const [name, address] of pages) {
  await page.goto(address, { waitUntil: "networkidle" });
  if (name === "11-change-impact" && file) {
    await page.getByLabel(/Changed files/).fill(file);
    await page.getByRole("button", { name: "Show impact" }).click();
  }
  await page.waitForTimeout(1500); // the graph layout settles
  await page.screenshot({ path: `${out}/${name}.png` });
  console.log(name);
}
await browser.close();
if (problems.length) console.log(problems.join("\n"));
