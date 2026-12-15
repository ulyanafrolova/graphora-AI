// Answers of the service turned into Cytoscape elements: a view only, no graph walking (research R2).
import type { ElementDefinition } from "cytoscape";

import { componentLabels, subfolders } from "./names";
import { dotsImage, PALETTE } from "./style";

import type { Answer, Component, ComponentLink, GraphDocument } from "@/api/types";
import type { Hidden, Level } from "@/state/route";

export interface ElementsInput {
  level: Level;
  component: string | null;
  components: Answer;
  graph: GraphDocument;
  hide: Hidden[];
  selected: string | null;
  impact: Set<string> | null;
  cycles?: Answer;
  hot?: Set<string>;
}

// the same rule as `_is_test` in backend/src/graphora/graph/queries.py (specs/022-components FR-002)
const TEST = /(^|\/)(tests?|__tests__|[^/]*\.Tests)\/|(_test|\.test|\.spec)\.|(^|\/)test_[^/]*\.py$/;

export function isTest(path: string): boolean {
  return TEST.test(path);
}

interface Pair {
  source: string;
  target: string;
  imports: number;
  resolved: boolean;
  typeOnly: boolean;
}

function filePairs(graph: GraphDocument): Pair[] {
  const pairs = new Map<string, Pair>();
  for (const e of graph.edges) {
    if (e.confidence === "unresolved" || !e.source.startsWith("file:") || e.target.startsWith("unresolved:")) continue;
    const key = `${e.source}->${e.target}`;
    const pair = pairs.get(key) ?? { source: e.source, target: e.target, imports: 0, resolved: false, typeOnly: true };
    pair.imports += 1;
    pair.resolved ||= e.confidence === "resolved";
    pair.typeOnly &&= e.type_only;
    pairs.set(key, pair);
  }
  return [...pairs.values()].sort((a, b) =>
    a.source === b.source ? cmp(a.target, b.target) : cmp(a.source, b.source),
  );
}

const cmp = (a: string, b: string) => (a < b ? -1 : a > b ? 1 : 0);
const label = (id: string) => id.slice(id.lastIndexOf("/") + 1).replace(/^(file|ext:[a-z]+):/, "");
const caption = (name: string, c: Component, impacted?: number) =>
  `${name}\n${c.file_count} ${c.file_count === 1 ? "file" : "files"}${impacted ? `\n${impacted} affected` : ""}`;
// a cycle is the more urgent fact, so it wins the one label a link has room for
const hover = (l: ComponentLink) =>
  `${l.in_cycle ? "cycle · " : ""}${l.imports} ${l.imports === 1 ? "import" : "imports"}`;
const linkLabel = (l: ComponentLink) =>
  l.in_cycle ? "cycle" : l.http > 0 ? `HTTP · ${l.http} ${l.http === 1 ? "route" : "routes"}` : "";
// colour number of the i-th component; the palette repeats after its last colour, 0 is no component
const hue = (i: number | undefined) => (i === undefined || i < 0 ? 0 : (i % PALETTE.length) + 1);
const classes = (...names: (string | false)[]) => names.filter(Boolean).join(" ");

export function toElements(input: ElementsInput): ElementDefinition[] {
  const comps = input.components.components ?? [];
  const names = componentLabels(comps.map((c) => c.name));
  const largest = Math.max(1, ...comps.map((c) => c.file_count));
  const where = new Map<string, number>();
  comps.forEach((c, i) => c.files.forEach((f) => where.set(f, i)));
  const loop = new Map<string, number>();
  (input.cycles?.groups ?? []).forEach((g, i) => g.files.forEach((f) => loop.set(f, i)));
  const inLoop = (a: string, b: string) => loop.has(a) && loop.get(a) === loop.get(b);
  const hideTests = input.hide.includes("tests");
  const hideExternal = input.hide.includes("external");
  const shownFile = (id: string) => !(hideTests && isTest(id.replace(/^file:/, "")));
  const els: ElementDefinition[] = [];

  const node = (id: string, data: Record<string, unknown>, cls: string, holds: string[] = []) => {
    const selected = input.selected === id || (input.selected !== null && holds.includes(input.selected));
    const impacted = (input.impact?.has(id) ?? false) || holds.some((f) => input.impact?.has(f));
    els.push({
      data: { id, ...data },
      classes: classes(
        cls,
        selected && "selected",
        impacted && "impacted",
        // a parent's opacity fades its children too, so groups are never dimmed
        input.impact !== null && !selected && !impacted && !cls.includes("cluster") && cls !== "box" && "dimmed",
      ),
    });
  };
  const edge = (source: string, target: string, data: Record<string, unknown>, cls: string) => {
    const on = (id: string) => input.selected === id || (input.impact?.has(id) ?? false);
    const lit = input.impact !== null && on(source) && on(target);
    els.push({
      data: { id: `${source}->${target}`, source, target, ...data },
      classes: classes(cls, lit && "impact", input.impact !== null && !lit && "dimmed"),
    });
  };
  const componentNode = (c: Component, i: number, extra = "") => {
    const impacted = input.impact === null ? {} : { impacted: c.files.filter((f) => input.impact?.has(f)).length };
    node(
      c.id,
      {
        label: names[i],
        caption: caption(names[i] ?? c.name, c, impacted.impacted),
        count: c.file_count,
        color: hue(i),
        kind: "component",
        size: Math.round(48 + 100 * Math.sqrt(c.file_count / largest)),
        dots: dotsImage(hue(i), c.file_count),
        ...impacted,
      },
      classes("component", extra, c.has_cycle && "cycle", c.files.some((f) => input.hot?.has(f)) && "hotspot"),
      c.files,
    );
  };

  if (input.level === "system") {
    comps.forEach((c, i) => componentNode(c, i));
    for (const l of input.components.links ?? []) {
      edge(
        l.source,
        l.target,
        { imports: l.imports, label: linkLabel(l), hover: hover(l) },
        classes("link between", l.heuristic > 0 && "heuristic", l.in_cycle && "cycle", l.http > 0 && "http"),
      );
    }
    return els;
  }

  if (input.level === "component") {
    const open = comps.findIndex((c) => c.id === input.component);
    const openId = comps[open]?.id;
    const linked = new Set<string>();
    for (const l of input.components.links ?? []) {
      if (l.source === openId) linked.add(l.target);
      if (l.target === openId) linked.add(l.source);
    }
    // the open component is not drawn: its files lie free in the middle, the components it is linked with collapsed
    // around them
    comps.forEach((c, i) => {
      if (i !== open) {
        if (linked.has(c.id)) componentNode(c, i, "neighbour");
        return;
      }
      // files in two or more subfolders sit in a box per subfolder, the ones right in the folder outside them
      const shownFiles = c.files.filter(shownFile);
      const sub = subfolders(shownFiles);
      const named = [...new Set([...sub.values()].filter(Boolean))].sort(cmp);
      const boxed = named.length >= 2;
      if (boxed)
        for (const name of named) node(`box:${c.id}:${name}`, { label: name, kind: "box", component: c.id }, "box");
      for (const f of shownFiles) {
        const parent = boxed && sub.get(f) ? { parent: `box:${c.id}:${sub.get(f) ?? ""}` } : {};
        node(f, { label: label(f), color: hue(i), kind: "file", component: c.id, ...parent }, "file");
      }
    });
    if (open < 0) return els;
    const inside = new Set(comps[open]?.files.filter(shownFile));
    const across = new Map<string, { imports: number; heuristic: boolean }>();
    const add = (key: string, p: Pair) => {
      const agg = across.get(key) ?? { imports: 0, heuristic: false };
      agg.imports += p.imports;
      agg.heuristic ||= !p.resolved;
      across.set(key, agg);
    };
    for (const p of filePairs(input.graph)) {
      const from = where.get(p.source);
      const to = where.get(p.target);
      if (inside.has(p.source) && inside.has(p.target)) {
        edge(
          p.source,
          p.target,
          { imports: p.imports },
          classes(
            "link quiet",
            !p.resolved && "heuristic",
            p.typeOnly && "type-only",
            inLoop(p.source, p.target) && "cycle",
          ),
        );
      } else if (inside.has(p.source) && to !== undefined && to !== open) {
        add(`${p.source}->${comps[to]?.id ?? ""}`, p);
      } else if (inside.has(p.target) && from !== undefined && from !== open) {
        add(`${comps[from]?.id ?? ""}->${p.target}`, p);
      }
    }
    for (const [key, agg] of across) {
      const [source = "", target = ""] = key.split("->");
      edge(source, target, { imports: agg.imports }, classes("link quiet", agg.heuristic && "heuristic"));
    }
    for (const l of input.components.links ?? []) {
      if (l.source === openId || l.target === openId || !linked.has(l.source) || !linked.has(l.target)) continue;
      edge(
        l.source,
        l.target,
        { imports: l.imports, label: linkLabel(l), hover: hover(l) },
        classes("link between quiet", l.heuristic > 0 && "heuristic", l.in_cycle && "cycle", l.http > 0 && "http"),
      );
    }
    return els;
  }

  // File level: every file is a dot in a cluster of its component, sized by the files that import it; only the
  // most-imported files, hotspots and the selection are labelled until the view is zoomed in
  const files = input.graph.nodes
    .filter((n) => n.kind === "file")
    .map((n) => n.id)
    .filter(shownFile)
    .sort(cmp);
  const shown = new Set(files);
  const pairs = filePairs(input.graph).filter(
    (p) => shown.has(p.source) && (shown.has(p.target) || (p.target.startsWith("ext:") && !hideExternal)),
  );
  const importers = new Map<string, number>();
  for (const p of pairs) if (p.source !== p.target) importers.set(p.target, (importers.get(p.target) ?? 0) + 1);
  const most = Math.max(1, ...importers.values());
  const ranked = [...files].sort((a, b) => (importers.get(b) ?? 0) - (importers.get(a) ?? 0) || cmp(a, b));
  const major = new Set(ranked.slice(0, Math.max(4, Math.ceil(files.length * 0.08))).filter((f) => importers.has(f)));
  const size = (id: string) => Math.round(8 + 18 * Math.sqrt((importers.get(id) ?? 0) / most));
  const group = (id: string) => (where.has(id) ? String(where.get(id)) : "~");
  comps.forEach((c, i) => {
    const count = c.files.filter((f) => shown.has(f)).length;
    if (count === 0) return;
    node(
      `cluster:${c.id}`,
      { label: `${names[i] ?? c.name} (${count})`, color: hue(i), kind: "cluster", component: c.id },
      "cluster",
    );
  });
  for (const f of files) {
    const i = where.get(f);
    node(
      f,
      {
        label: label(f),
        color: hue(i),
        kind: "file",
        size: size(f),
        group: group(f),
        major: major.has(f), // hotspots are marked by their glow, not by a label
        ...(i === undefined ? {} : { parent: `cluster:${comps[i]?.id ?? ""}` }),
      },
      classes("file", input.hot?.has(f) === true && "hotspot"),
    );
  }
  const externals = [...new Set(pairs.filter((p) => p.target.startsWith("ext:")).map((p) => p.target))].sort(cmp);
  if (externals.length)
    node("cluster:external", { label: `external (${externals.length})`, kind: "cluster" }, "cluster external-cluster");
  for (const x of externals)
    node(x, { label: label(x), kind: "external", size: size(x), group: "~", parent: "cluster:external" }, "external");
  for (const p of pairs) {
    edge(
      p.source,
      p.target,
      {
        imports: p.imports,
        fine: true,
        color: hue(where.get(p.source)),
        cross: group(p.source) !== group(p.target),
      },
      classes(
        "link",
        !p.resolved && "heuristic",
        p.typeOnly && "type-only",
        p.target.startsWith("ext:") && "external",
        inLoop(p.source, p.target) && "cycle",
      ),
    );
  }
  return els;
}
