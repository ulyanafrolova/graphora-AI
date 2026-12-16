import type { StylesheetJson } from "cytoscape";

// The same values as src/styles/tokens.css; Cytoscape cannot read CSS variables.
export const PALETTE = [
  "#58a6ff",
  "#3fb950",
  "#a371f7",
  "#db6d28",
  "#db61a2",
  "#d29922",
  "#8b949e",
  "#39c5cf",
  "#f0883e",
  "#7ee787",
  "#d2a8ff",
  "#ffa198",
  "#79c0ff",
  "#e3b341",
];
export const COLOR = {
  bg: "#0b0e14", // --bg in styles/tokens.css: the background of exported and minimap images
  text: "#e6edf3",
  muted: "#8b949e",
  edge: "#4b5563",
  panel: "#12161e",
  heuristic: "#d29922",
  cycle: "#f85149",
  impact: "#58a6ff",
  selected: "#a371f7",
};

function dotImage(color: number): string {
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="8" height="8" viewBox="0 0 8 8"><circle cx="4" cy="4" r="4" fill="${paletteColor(color)}"/></svg>`;
  return `data:image/svg+xml;utf8,${encodeURIComponent(svg)}`;
}

export function paletteColor(index: number): string {
  return index > 0 ? (PALETTE[(index - 1) % PALETTE.length] ?? COLOR.muted) : COLOR.muted;
}

// where the dots of a component circle sit, in a 100 × 100 box: they stand for its files, not one dot per file
const DOTS = [
  [38, 34],
  [62, 36],
  [30, 56],
  [70, 58],
  [50, 50],
  [48, 70],
];

/** The picture inside a component circle: up to six dots in its colour. */
export function dotsImage(color: number, files: number): string {
  const fill = paletteColor(color);
  const dots = DOTS.slice(0, Math.min(DOTS.length, Math.max(files, 1)))
    .map(([x, y]) => `<circle cx="${x}" cy="${y}" r="4.5" fill="${fill}"/>`)
    .join("");
  return `data:image/svg+xml;utf8,${encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100" viewBox="0 0 100 100">${dots}</svg>`)}`;
}

export const STYLE: StylesheetJson = [
  {
    selector: "node",
    style: {
      label: "data(label)",
      color: COLOR.text,
      "font-size": 12,
      "font-family": "SF Mono, Menlo, monospace",
      "text-valign": "bottom",
      "text-margin-y": 6,
      "background-color": COLOR.panel,
      "border-width": 2,
      "border-color": COLOR.muted,
    },
  },
  {
    selector: "node.component",
    style: {
      shape: "ellipse",
      width: "data(size)",
      height: "data(size)",
      label: "data(caption)",
      "text-wrap": "wrap",
      "text-margin-y": 8,
      "font-size": 15,
      "font-weight": "bold",
      "font-family": "-apple-system, Inter, sans-serif",
      "background-image": "data(dots)",
      "background-fit": "contain",
    },
  },
  // a file of an open component: a pill with a dot of its component's colour before the name
  {
    selector: "node.file",
    style: {
      shape: "round-rectangle",
      width: "label",
      height: 30,
      padding: "14px",
      "text-valign": "center",
      "text-margin-y": 0,
      "text-margin-x": 4,
      "font-family": "-apple-system, Inter, sans-serif",
      "font-size": 14,
      "border-width": 1,
      "border-opacity": 0.7,
      "background-position-x": "9px",
      "background-width": "8px",
      "background-height": "8px",
      "background-clip": "none",
    },
  },
  {
    selector: "node.file.selected",
    style: { "font-size": 18, "font-weight": "bold", height: 40, "border-width": 2 },
  },
  {
    selector: "node.external",
    style: {
      shape: "round-rectangle",
      width: "label",
      height: 22,
      padding: "4px",
      "border-style": "dotted",
      color: COLOR.muted,
      "text-valign": "center",
      "text-margin-y": 0,
    },
  },
  // the components around an open one: small dashed circles, the files in the middle matter here
  {
    selector: "node.neighbour",
    style: { width: 64, height: 64, "border-style": "dashed", "font-size": 15, "text-margin-y": 6 },
  },
  { selector: "node.selected", style: { "border-color": COLOR.selected, "border-width": 4 } },
  { selector: "node.impacted", style: { "border-color": COLOR.impact, "border-width": 3 } },
  { selector: "node.dimmed", style: { opacity: 0.35 } },
  {
    selector: "edge",
    style: {
      width: "mapData(imports, 1, 30, 1.5, 8)",
      "line-color": COLOR.edge,
      "target-arrow-color": COLOR.edge,
      "target-arrow-shape": "triangle",
      "arrow-scale": 0.8,
      "curve-style": "bezier",
      opacity: 0.85,
    },
  },
  // links between components: straight and thick like the mockup, the arrow left out
  {
    selector: "edge.between",
    style: {
      width: "mapData(imports, 1, 30, 2, 9)",
      "curve-style": "straight",
      "target-arrow-shape": "none",
      label: "data(label)",
      color: COLOR.muted,
      "font-size": 12,
      "font-family": "SF Mono, Menlo, monospace",
      "text-background-color": COLOR.bg,
      "text-background-opacity": 1,
      "text-background-padding": "3px",
    },
  },
  { selector: "edge.type-only", style: { "line-style": "dotted" } },
  {
    selector: "edge.heuristic",
    style: { "line-style": "dashed", "line-color": COLOR.heuristic, "target-arrow-color": COLOR.heuristic },
  },
  { selector: "edge.cycle", style: { "line-color": COLOR.cycle, "target-arrow-color": COLOR.cycle } },
  { selector: "edge.between.cycle", style: { color: COLOR.cycle } },
  {
    selector: "edge.between.http",
    style: {
      "line-style": "dashed",
      "line-dash-pattern": [8, 5],
      "line-color": COLOR.heuristic,
      color: COLOR.heuristic,
    },
  },
  // an open component's links stay in the background until a file is hovered or selected (focus, below)
  { selector: "edge.quiet", style: { opacity: 0.18 } },
  { selector: "edge.quiet.cycle", style: { opacity: 0.6 } },
  {
    selector: "edge.impact",
    style: { "line-color": COLOR.impact, "target-arrow-color": COLOR.impact, width: 3, opacity: 1 },
  },
  { selector: "edge.dimmed", style: { opacity: 0.12 } },
];

for (let i = 1; i <= PALETTE.length; i++) {
  STYLE.push({ selector: `node[color = ${i}]`, style: { "border-color": paletteColor(i) } });
  STYLE.push({
    selector: `node.component[color = ${i}]`,
    style: { "background-color": paletteColor(i), "background-opacity": 0.12, "border-color": paletteColor(i) },
  });
}
for (let i = 1; i <= PALETTE.length; i++)
  STYLE.push({ selector: `node.file[color = ${i}]`, style: { "background-image": dotImage(i) } });
STYLE.push({
  selector: "node.hotspot",
  style: {
    "underlay-color": COLOR.cycle,
    "underlay-opacity": 0.35,
    "underlay-padding": 8,
    "underlay-shape": "ellipse",
  },
});

// File level: dots in clusters (elements.ts, clusterLayout in cy.ts)
const SANS = "-apple-system, Inter, Segoe UI, sans-serif";
STYLE.push(
  // Component level: a subfolder of the open component, drawn around its files
  {
    selector: "node.box",
    style: {
      shape: "round-rectangle",
      padding: "18px",
      "background-color": COLOR.panel,
      "background-opacity": 0.35,
      "border-width": 1,
      "border-style": "dashed",
      "border-color": COLOR.muted,
      "border-opacity": 0.5,
      label: "data(label)",
      "text-valign": "top",
      "text-halign": "left",
      "text-margin-x": 14,
      "text-margin-y": -4,
      color: COLOR.muted,
      "font-family": SANS,
      "font-size": 20,
      "font-weight": "bold",
      "min-zoomed-font-size": 0,
    },
  },
  { selector: "node.box.faded", style: { opacity: 1 } },
  {
    selector: "node.cluster",
    style: {
      shape: "round-rectangle",
      padding: "22px",
      "background-opacity": 0,
      "border-width": 0,
      label: "data(label)",
      "text-valign": "top",
      "text-halign": "center",
      "text-margin-y": 10,
      color: COLOR.text,
      "font-family": SANS,
      "font-size": 13,
      "font-weight": "bold",
      "text-background-color": COLOR.panel,
      "text-background-opacity": 1,
      "text-background-padding": "5px",
      "text-background-shape": "roundrectangle",
      "text-border-width": 1,
      "text-border-opacity": 1,
      "min-zoomed-font-size": 0,
    },
  },
  {
    selector: "node.file[size], node.external[size]",
    style: {
      shape: "ellipse",
      width: "data(size)",
      height: "data(size)",
      padding: "0px",
      "border-width": 0,
      "background-image": "none",
      "background-opacity": 0.95,
      label: "data(label)",
      "text-valign": "bottom",
      "text-margin-y": 4,
      color: COLOR.muted,
      "font-family": SANS,
      "font-size": 11,
      "text-outline-color": COLOR.bg,
      "text-outline-width": 2,
      "min-zoomed-font-size": 13, // most labels appear only from about 1.3× zoom
    },
  },
  { selector: "node.external[size]", style: { "background-color": COLOR.muted, "background-opacity": 0.5 } },
  {
    selector: "node.external-cluster",
    style: { "background-color": COLOR.muted, "text-border-color": COLOR.muted, color: COLOR.muted },
  },
  {
    selector: "node.file[?major]",
    style: { color: COLOR.text, "font-size": 13, "font-weight": "bold", "min-zoomed-font-size": 6 },
  },
  {
    selector: "edge[?fine]",
    style: {
      width: 1,
      opacity: 0.22,
      "curve-style": "haystack",
      "haystack-radius": 0,
      "target-arrow-shape": "none",
    },
  },
  { selector: "edge[?fine][?cross]", style: { opacity: 0.1 } },
  { selector: "edge[?fine].external", style: { opacity: 0.03 } }, // shown on focus: the fan to packages hides the rest
  { selector: "edge[?fine].cycle", style: { opacity: 0.55 } },
  // hover or selection: the node, its neighbours and their links stand out, the rest fades
  { selector: "node.faded", style: { opacity: 0.15 } },
  { selector: "node.hotspot.faded", style: { "underlay-opacity": 0.04 } }, // opacity leaves the glow as it is
  { selector: "node.cluster.faded", style: { opacity: 1 } },
  { selector: "edge.faded", style: { opacity: 0.03 } },
  {
    selector: "node.focus",
    style: { color: COLOR.text, "min-zoomed-font-size": 0, "z-index": 10, opacity: 1 },
  },
  {
    selector: "edge.focus",
    style: {
      opacity: 0.95,
      width: 1.6,
      "curve-style": "straight",
      "target-arrow-shape": "triangle",
      "arrow-scale": 0.7,
      "z-index": 10,
    },
  },
  // links of the component in focus say how many imports they stand for
  { selector: "edge.between.focus", style: { label: "data(hover)", width: "mapData(imports, 1, 30, 2, 9)" } },
);
for (let i = 1; i <= PALETTE.length; i++) {
  STYLE.push(
    {
      selector: `node.cluster[color = ${i}]`,
      style: { "background-color": paletteColor(i), "text-border-color": paletteColor(i) },
    },
    { selector: `node.file[size][color = ${i}]`, style: { "background-color": paletteColor(i) } },
    {
      selector: `edge[?fine][color = ${i}]`,
      style: { "line-color": paletteColor(i), "target-arrow-color": paletteColor(i) },
    },
  );
}
STYLE.push({ selector: "edge[?fine].cycle", style: { "line-color": COLOR.cycle, "target-arrow-color": COLOR.cycle } });
// impact mode keeps its look on the file level: these come after the faint links above
STYLE.push(
  {
    selector: "edge[?fine].impact",
    style: {
      "line-color": COLOR.impact,
      "target-arrow-color": COLOR.impact,
      opacity: 1,
      width: 2,
      "curve-style": "straight",
      "target-arrow-shape": "triangle",
      "arrow-scale": 0.7,
    },
  },
  { selector: "edge[?fine].dimmed", style: { opacity: 0.03 } },
);
STYLE.push({
  selector: "node.file[size].selected",
  style: { "border-width": 3, "border-color": COLOR.text, "min-zoomed-font-size": 0, color: COLOR.text },
});
STYLE.push({ selector: "node.file[size].impacted", style: { "border-width": 3, "border-color": COLOR.impact } });
STYLE.push({ selector: "node.selected", style: { "border-color": COLOR.selected, "border-width": 4 } });
// a file just opened from another screen or a list: a glow for a moment, so the eye finds it
export const LOCATED = {
  selector: "node.located",
  style: { "underlay-color": COLOR.selected, "underlay-opacity": 0.5, "underlay-padding": 18, "underlay-shape": "ellipse" },
} as const;
STYLE.push(LOCATED as unknown as (typeof STYLE)[number]);
STYLE.push({ selector: "node.impacted", style: { "border-color": COLOR.impact, "border-width": 3 } });
